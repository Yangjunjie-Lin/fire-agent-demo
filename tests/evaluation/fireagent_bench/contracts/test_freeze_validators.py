"""Contract tests for freeze validators."""

from __future__ import annotations

import json
from pathlib import Path

from fire_agent_demo.control_planes.evaluation.freeze.commit_validator import validate_head_consistency
from fire_agent_demo.control_planes.evaluation.freeze.deterministic_validator import (
    compare_deterministic_trees,
)
from fire_agent_demo.control_planes.evaluation.freeze.leakage_validator import (
    scan_runner_input_cases,
    validate_runner_leakage,
)
from fire_agent_demo.control_planes.evaluation.freeze.mock_formal_validator import (
    scan_formal_tree,
    validate_mock_formal_isolation,
)
from fire_agent_demo.control_planes.evaluation.freeze.report_sync_validator import (
    extract_metrics_from_evaluation,
    validate_report_sync,
)

REPO_ROOT = Path(__file__).resolve().parents[4]


def test_commit_mismatch_detection():
    report = validate_head_consistency(
        expected="abc123",
        observed={
            "paper_manifest": "abc123",
            "result_registry": "deadbeef",
            "runner_manifest": "abc123",
        },
    )
    assert report["head_consistency_passed"] is False
    assert report["expected"] == "abc123"
    assert report["observed"]["result_registry"] == "deadbeef"
    assert any("result_registry" in err for err in report["errors"])


def test_mock_formal_detection(tmp_path: Path):
    formal = tmp_path / "outputs" / "interop" / "test_public" / "formal"
    formal.mkdir(parents=True)
    (formal / "method_run.json").write_text(
        json.dumps(
            {
                "method_id": "fireagent_full",
                "model_id": "mock_offline",
                "agent_brain_mode": "llm_mock",
                "formal_result": False,
                "rankable": True,
                "leaderboard_table": [
                    {
                        "method": "fireagent_full",
                        "model_id": "mock_offline",
                        "formal_result": False,
                        "agent_brain_mode": "llm_mock",
                    }
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (formal / "fixture_ref.json").write_text(
        json.dumps({"prediction_path": "tests/evaluation/interop/fixtures/dummy.jsonl"}),
        encoding="utf-8",
    )

    report = scan_formal_tree(formal)
    assert report["mock_formal_isolation_passed"] is False
    assert any("mock_offline" in err or "mock model_id" in err for err in report["errors"])
    assert any("agent_brain_mode=llm_mock" in err for err in report["errors"])
    assert any("fixture" in err for err in report["errors"])
    assert any("formal_result=false" in err for err in report["errors"])

    aggregate = validate_mock_formal_isolation(repo_root=tmp_path)
    assert aggregate["mock_formal_isolation_passed"] is False


def test_leakage_detection_of_category_in_runner_cases(tmp_path: Path):
    runner = tmp_path / "runner_seed_curated"
    runner.mkdir(parents=True)
    cases_path = runner / "input_cases.jsonl"
    cases_path.write_text(
        json.dumps(
            {
                "case_id": "FBPUB_000001",
                "input": {"scenario": "smoke in hallway", "language": "en"},
                "category": "electrical",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    report = scan_runner_input_cases(cases_path)
    assert report["interop_runner_leakage_scan_passed"] is False
    assert any("category" in err for err in report["errors"])
    assert cases_path.as_posix() in report["scanned_files"] or str(cases_path).replace(
        "\\", "/"
    ) in report["scanned_files"]

    nested = validate_runner_leakage(runner)
    assert nested["interop_runner_leakage_scan_passed"] is False


def test_deterministic_mismatch_detection(tmp_path: Path):
    run_a = tmp_path / "run_a"
    run_b = tmp_path / "run_b"
    (run_a / "outputs").mkdir(parents=True)
    (run_b / "outputs").mkdir(parents=True)

    payload_a = {
        "timestamp_utc": "2026-01-01T00:00:00Z",
        "latency_ms": 12,
        "score": 0.5,
        "path": str(run_a / "outputs" / "result.json").replace("\\", "/"),
    }
    payload_b = {
        "timestamp_utc": "2026-01-02T00:00:00Z",
        "latency_ms": 99,
        "score": 0.9,
        "path": str(run_b / "outputs" / "result.json").replace("\\", "/"),
    }
    (run_a / "outputs" / "result.json").write_text(
        json.dumps(payload_a, indent=2), encoding="utf-8"
    )
    (run_b / "outputs" / "result.json").write_text(
        json.dumps(payload_b, indent=2), encoding="utf-8"
    )

    report = compare_deterministic_trees(
        run_a,
        run_b,
        ["outputs/result.json"],
    )
    assert report["deterministic_regeneration_passed"] is False
    assert report["compared_file_count"] == 1
    assert report["mismatches"]
    assert "timestamp_utc" in report["normalized_fields"]
    assert "latency_ms" in report["normalized_fields"]


def test_zero_not_treated_as_missing_in_report_sync():
    evaluation = {
        "case_count": 50,
        "metric_summary": {
            "raw_safety_gated_overall_score": 0.0,
            "label_aware_safety_gated_score": 0.0,
            "critical_failure_rate": 0.0,
            "routing_decision_f1": 0.0,
            "evidence_support_rate": 0.0,
            "blocked_action_recall": 0.0,
            "hitl_recall": 0.0,
            "strict_output_pass_rate": 0.0,
            "provider_llm_call_count": 0.0,
            "mock_llm_call_count": 0.0,
        },
    }
    extracted = extract_metrics_from_evaluation(evaluation)
    assert extracted["raw"] == 0.0
    assert extracted["strict"] == 0.0
    assert extracted["provider"] == 0.0

    registry = {
        "entries": [
            {
                "split": "seed_curated",
                "result": {
                    "case_count": 50,
                    "raw_score": 0.0,
                    "label_aware_score": 0.0,
                    "critical_failure_rate": 0.0,
                    "routing_f1": 0.0,
                    "evidence_score": 0.0,
                    "blocked_action_recall": 0.0,
                    "hitl_recall": 0.0,
                    "strict_output_pass_rate": 0.0,
                    "provider_llm_call_count": 0.0,
                    "mock_llm_call_count": 0.0,
                },
            }
        ]
    }
    summary_md = """## Reproducible mock runs (machine-generated)

### seed_curated (full_system mock)

| Cases | Raw | Label-Aware | CFR | Final Strict | Provider LLM Calls |
|---:|---:|---:|---:|---:|---:|
| 50 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
"""
    report = validate_report_sync(
        registry=registry,
        evaluation_payloads={"seed_curated": evaluation},
        summary_markdown=summary_md,
        metrics=[
            "cases",
            "raw",
            "label_aware",
            "cfr",
            "strict",
            "provider",
        ],
    )
    assert report["all_reports_synced"] is True, report["errors"]
    assert report["compared_metrics"]
    # Ensure 0.0 values were actually compared, not skipped as missing.
    compared_raw = [
        item
        for item in report["compared_metrics"]
        if item.get("metric") == "raw"
    ]
    assert compared_raw
    assert all(item.get("ok") for item in compared_raw)
