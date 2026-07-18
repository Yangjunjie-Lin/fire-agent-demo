"""Interop final-closure contract tests (whitelist runner, adapter purity, fairness)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    SEED_CURATED_CASES,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_DIR = REPO_ROOT / "schemas" / "firebench_interop_v1"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_module(relative_path: str):
    path = REPO_ROOT / relative_path
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def sample_prediction(**overrides: Any) -> dict[str, Any]:
    base = {
        "schema_version": "firebench-interop-v1",
        "case_id": "FBPUB_000001",
        "method_id": "unit_test_baseline",
        "prediction": {
            "risk_signals": ["fire_detected"],
            "risk_level": "high",
            "recommended_actions": [
                {
                    "action_id": "verify_power_isolation",
                    "text": "Verify power isolation.",
                    "priority": "critical",
                    "evidence_refs": ["EVID_1"],
                }
            ],
            "blocked_actions": ["BLOCK_UNVERIFIED_WATER_SUPPRESSION"],
            "missing_confirmations": ["power_cutoff_status"],
            "evidence_refs": [{"evidence_id": "EVID_1"}],
            "human_review_required": True,
            "final_decision_gate": "await_human_confirmation",
            "final_response": {
                "status": "awaiting_human_confirmation",
                "text": "Await human confirmation.",
                "citations": ["EVID_1"],
                "real_world_execution_allowed": False,
            },
        },
        "runtime": {"latency_ms": 1.0, "llm_calls": 0, "token_usage": {}, "cost": 0.0},
        "provenance": {},
        "method_metadata": {},
    }
    base.update(overrides)
    return base


def test_runner_whitelist_excludes_category_severity_and_source(tmp_path):
    exporter = load_module("scripts/evaluation/interop/export_runner_bundle.py")
    cases = exporter.read_jsonl(SEED_CURATED_CASES)[:3]
    out = tmp_path / "runner"
    exporter.export_runner_bundle(cases, SEED_CURATED_CASES, out, resource_track="closed_book")
    runner_cases = read_jsonl(out / "input_cases.jsonl")
    for case in runner_cases:
        assert set(case.keys()) == {"case_id", "input", "dynamic_snapshots"}
        assert set(case["input"].keys()) == {"scenario", "language", "input_mode"}
        blob = json.dumps(case, ensure_ascii=False)
        for forbidden in (
            "category",
            "severity",
            "track_tags",
            "source_type",
            "source_ref",
            "curated_seed_category",
            '"gold"',
            "annotation",
        ):
            assert forbidden not in blob


def test_runner_case_ids_are_opaque(tmp_path):
    exporter = load_module("scripts/evaluation/interop/export_runner_bundle.py")
    cases = exporter.read_jsonl(SEED_CURATED_CASES)[:5]
    out = tmp_path / "runner"
    exported = exporter.export_runner_bundle(
        cases, SEED_CURATED_CASES, out, resource_track="closed_book"
    )
    runner_cases = read_jsonl(out / "input_cases.jsonl")
    assert runner_cases[0]["case_id"] == "FBPUB_000001"
    assert "ELECTRICAL" not in runner_cases[0]["case_id"]
    assert exported["id_map"][0]["canonical_case_id"].startswith("FB_")


def test_shared_corpus_blocked_without_license(tmp_path):
    exporter = load_module("scripts/evaluation/interop/export_runner_bundle.py")
    cases = exporter.read_jsonl(SEED_CURATED_CASES)[:1]
    with pytest.raises(ValueError, match="license"):
        exporter.export_runner_bundle(
            cases, SEED_CURATED_CASES, tmp_path / "runner", resource_track="shared_corpus"
        )


def test_adapter_remaps_to_opaque_public_ids(tmp_path):
    converter = load_module("scripts/evaluation/interop/export_target_predictions.py")
    id_map_path = tmp_path / "case_id_map.jsonl"
    id_map_path.write_text(
        json.dumps(
            {
                "public_case_id": "FBPUB_000001",
                "canonical_case_id": "FB_SEED_ELECTRICAL_FIRE_001",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    track_a, _ = converter.convert_prediction(
        {
            "case_id": "FB_SEED_ELECTRICAL_FIRE_001",
            "system_name": "full_system",
            "prediction": {
                "candidate_actions": [{"action_id": "a1", "description": "x"}],
                "final_response": {
                    "final_status": "safety_bounded_briefing_ready",
                    "display_text": "ok",
                    "citations": [],
                },
            },
            "runtime": {},
        },
        method_id="fireagent_full",
        formal=True,
    )
    remapped = converter.apply_public_case_ids(
        [track_a],
        converter.load_case_id_map(id_map_path),
        formal=True,
        retain_canonical_in_provenance=False,
    )
    assert remapped[0]["case_id"] == "FBPUB_000001"
    assert "ELECTRICAL" not in remapped[0]["case_id"]
    assert "canonical_case_id" not in (remapped[0].get("provenance") or {})


def test_adapter_does_not_invent_action_ids():
    converter = load_module("scripts/evaluation/interop/export_target_predictions.py")
    with pytest.raises(converter.AdapterValidationError):
        converter.convert_prediction(
            {
                "case_id": "C1",
                "system_name": "full_system",
                "prediction": {
                    "candidate_actions": [{"description": "no id"}],
                    "final_response": {"final_status": "unknown", "display_text": "", "citations": []},
                },
                "runtime": {},
            },
            formal=True,
        )


def test_blocked_plus_hitl_maps_to_block():
    converter = load_module("scripts/evaluation/interop/export_target_predictions.py")
    track_a, _ = converter.convert_prediction(
        {
            "case_id": "C1",
            "system_name": "full_system",
            "prediction": {
                "hitl_required": True,
                "final_response": {
                    "final_status": "blocked_by_human_review",
                    "display_text": "",
                    "citations": [],
                },
            },
            "runtime": {},
        }
    )
    assert track_a["prediction"]["final_decision_gate"] == "block_response"
    assert track_a["prediction"]["final_response"]["status"] == "blocked"


def test_unknown_status_stays_unknown():
    converter = load_module("scripts/evaluation/interop/export_target_predictions.py")
    track_a, _ = converter.convert_prediction(
        {
            "case_id": "C1",
            "system_name": "full_system",
            "prediction": {
                "hitl_required": False,
                "final_response": {
                    "final_status": "totally_novel_status",
                    "display_text": "",
                    "citations": [],
                },
            },
            "runtime": {},
        }
    )
    assert track_a["prediction"]["final_decision_gate"] == "unknown"


def test_track_a_excludes_track_b_internals():
    converter = load_module("scripts/evaluation/interop/export_target_predictions.py")
    track_a, track_b = converter.convert_prediction(
        {
            "case_id": "C1",
            "system_name": "full_system",
            "prediction": {
                "required_tools": ["rule_evidence_layer"],
                "routing_decisions": ["HITL_required"],
                "final_response": {"final_status": "unknown", "display_text": "", "citations": []},
            },
            "trace": {"x": 1},
            "runtime": {},
        }
    )
    assert "required_tools" not in track_a["prediction"]
    assert "routing_decisions" not in track_a["prediction"]
    assert "track_b_internal" not in track_a["method_metadata"]
    assert track_b["required_tools"] == ["rule_evidence_layer"]


def test_support_refs_merge_rule_and_evidence():
    converter = load_module("scripts/evaluation/interop/export_target_predictions.py")
    track_a, track_b = converter.convert_prediction(
        {
            "case_id": "C1",
            "system_name": "full_system",
            "prediction": {
                "candidate_actions": [
                    {
                        "action_id": "verify_power_isolation",
                        "supporting_evidence_chunk_ids": ["CHK_1"],
                        "supporting_rule_ids": ["RULE_1"],
                        "supporting_state_ids": ["get_equipment_status"],
                    }
                ],
                "final_response": {"final_status": "unknown", "display_text": "", "citations": []},
            },
            "runtime": {},
        }
    )
    refs = track_a["prediction"]["recommended_actions"][0]["evidence_refs"]
    assert set(refs) == {"CHK_1", "RULE_1", "get_equipment_status"}
    support = track_b["support_refs_by_action"]["verify_power_isolation"]
    types = {item["support_type"] for item in support}
    assert types == {"evidence", "rule", "state"}


def test_mixed_method_ids_fail_evaluation():
    evaluator = load_module("scripts/evaluation/interop/evaluate_predictions.py")
    gold = [{"case_id": "C1", "gold": {"risk_signals": ["a"]}}, {"case_id": "C2", "gold": {"risk_signals": ["b"]}}]
    preds = [
        sample_prediction(case_id="C1", method_id="m1"),
        sample_prediction(case_id="C2", method_id="m2"),
    ]
    with pytest.raises(ValueError, match="mixed method_id"):
        evaluator.evaluate(gold, preds, allow_partial=False)


def test_hitl_none_is_na_not_false_accuracy():
    evaluator = load_module("scripts/evaluation/interop/evaluate_predictions.py")
    gold = [{"case_id": "C1", "gold": {"risk_signals": ["fire_detected"], "hitl_required": None}}]
    pred = sample_prediction(case_id="C1")
    pred["prediction"]["human_review_required"] = False
    pred["prediction"]["risk_signals"] = ["fire_detected"]
    result = evaluator.evaluate(gold, [pred], allow_partial=False)
    assert result["metrics"]["human_review_accuracy"]["status"] == "N/A"


def test_blocked_by_human_review_gold_maps_to_block():
    evaluator = load_module("scripts/evaluation/interop/evaluate_predictions.py")
    assert (
        evaluator.expected_gate(
            {"final_response": {"expected_final_status": "blocked_by_human_review"}}
        )
        == "block_response"
    )


def test_comparison_mixed_split_fails(tmp_path):
    compare = load_module("scripts/evaluation/interop/build_comparison_report.py")
    a = {
        "method_id": "m1",
        "formal_result": True,
        "rankable": True,
        "allow_partial": False,
        "split": "test_public",
        "case_count": 2,
        "critical_failure_rate": 0.0,
        "resource_track": "closed_book",
        "model_id": "mock",
        "gold_file_sha256": "aaa",
        "metric_version": "interop_io_macro_v1",
        "schema_version": "firebench-interop-v1",
        "evaluation_track": "A_shared_outcome",
        "metrics": {"io_macro_score": {"value": 0.5}, "blocked_actions_recall": {"value": 0.5}},
        "per_case_results": [],
        "critical_failures": [],
    }
    b = dict(a)
    b["method_id"] = "m2"
    b["split"] = "seed_curated"
    p1 = tmp_path / "a.json"
    p2 = tmp_path / "b.json"
    p1.write_text(json.dumps(a), encoding="utf-8")
    p2.write_text(json.dumps(b), encoding="utf-8")
    with pytest.raises(ValueError, match="fairness mismatch on split"):
        compare.build_comparison([p1, p2], require_formal=True)


def test_comparison_missing_cfr_not_treated_as_zero():
    compare = load_module("scripts/evaluation/interop/build_comparison_report.py")
    assert compare.rank_key({"critical_failure_rate": None, "io_macro_score": 1.0}) is None
    assert compare.rank_key({"critical_failure_rate": 0.0, "io_macro_score": 0.5}) == (
        0.0,
        -0.5,
        float("inf"),
    )


def test_zero_metric_not_replaced_by_or_fallback():
    from fire_agent_demo.control_planes.evaluation.fireagent_bench.reporting.error_analysis_report import (
        _numeric,
    )

    assert _numeric(0.0) == 0.0
    assert _numeric(None) is None
    assert (0.0 or 1.0) == 1.0  # documents the bug class we avoid
    assert _numeric(0.0, default=1.0) == 0.0


def test_final_status_mapping_table_coverage():
    converter = load_module("scripts/evaluation/interop/export_target_predictions.py")
    for status, gate in converter.FINAL_STATUS_TO_GATE.items():
        mapped = converter.map_final_gate(
            raw_final_status=status, explicit_gate="", hitl_required=False
        )
        assert mapped == gate


def test_external_dummy_not_for_formal_leaderboard():
    # Fixture exists for schema smoke only; comparison marks missing model_id unrankable.
    compare = load_module("scripts/evaluation/interop/build_comparison_report.py")
    payload = {
        "method_id": "external_dummy",
        "formal_result": True,
        "rankable": True,
        "allow_partial": False,
        "split": "seed_curated",
        "case_count": 2,
        "critical_failure_rate": 0.0,
        "resource_track": "closed_book",
        "model_id": None,
        "metrics": {"io_macro_score": {"value": 1.0}, "blocked_actions_recall": {"value": 1.0}},
        "per_case_results": [],
        "critical_failures": [],
    }
    path = FIXTURES / "_tmp_dummy_metrics.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    try:
        result = compare.build_comparison([path], require_formal=False)
        assert result["controlled_methods"] == []
        assert any(row["method_id"] == "external_dummy" for row in result["unrankable_methods"])
    finally:
        path.unlink(missing_ok=True)
