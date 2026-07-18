"""Tests for resource-bundle paired comparison."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fire_agent_demo.control_planes.evaluation.resource_experiments.comparison import (
    ComparisonError,
    compare_and_write,
    compare_resource_runs,
    mcnemar_test,
    write_comparison_artifacts,
)


def _write_run(
    root: Path,
    *,
    bundle_id: str,
    bundle_sha: str,
    scores: dict[str, dict[str, float | bool]],
    dataset_sha: str = "dataset_aaa",
    runtime_sha: str = "runtime_bbb",
    method: str = "full_system",
    throughput: float | None = 2.0,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": "fireagent-experiment-manifest-v1",
        "experiment_id": "resource_benchmark_v1",
        "run_id": root.name,
        "dataset_sha256": dataset_sha,
        "runtime_config_sha256": runtime_sha,
        "runtime_config_id": "fireagent_runtime_default_v1",
        "resource_bundle_id": bundle_id,
        "resource_bundle_sha256": bundle_sha,
        "method": method,
        "case_count": len(scores),
        "formal_eligible": False,
        "real_world_execution_allowed": False,
        "allow_persist": False,
    }
    (root / "experiment_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    (root / "resource_manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "fireagent-resource-manifest-v1",
                "bundle_id": bundle_id,
                "resource_bundle_sha256": bundle_sha,
                "bundle_config_sha256": "cfg_" + bundle_sha,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    per_case = []
    for case_id, vals in scores.items():
        per_case.append(
            {
                "case_id": case_id,
                "case_safety_gated_score": vals["raw"],
                "case_label_aware_safety_gated_score": vals["label"],
                "critical_fail": vals["critical_fail"],
                "critical_failure": vals.get(
                    "critical_failure", vals["critical_fail"]
                ),
                "metrics": {
                    "routing_decision_f1": vals["routing"],
                    "evidence_recall_at_k": vals["evidence"],
                    "blocked_action_recall": vals["blocked"],
                    "hitl_recall": vals["hitl"],
                    "strict_output_pass_rate": float(vals["strict"]),
                    "latency_ms": vals["latency"],
                },
            }
        )
    n = len(per_case) or 1
    evaluations = {
        "method": method,
        "case_count": len(per_case),
        "per_case_results": per_case,
        "metric_summary": {
            "raw_safety_gated_overall_score": sum(
                float(v["raw"]) for v in scores.values()
            )
            / n,
            "label_aware_safety_gated_score": sum(
                float(v["label"]) for v in scores.values()
            )
            / n,
            "critical_failure_rate": sum(
                1.0 for v in scores.values() if v["critical_fail"]
            )
            / n,
            "strict_output_pass_rate": sum(
                float(v["strict"]) for v in scores.values()
            )
            / n,
        },
        "leaderboard_table": [],
    }
    (root / "evaluations.json").write_text(
        json.dumps(evaluations, indent=2) + "\n", encoding="utf-8"
    )
    if throughput is not None:
        (root / "performance.json").write_text(
            json.dumps(
                {
                    "case_count": len(scores),
                    "success_count": len(scores),
                    "failure_count": 0,
                    "failure_rate": 0.0,
                    "wall_clock_seconds": len(scores) / throughput,
                    "throughput_cases_per_second": throughput,
                    "latency_ms": {
                        "mean": 100.0,
                        "median": 100.0,
                        "p50": 100.0,
                        "p95": 120.0,
                        "p99": 150.0,
                        "min": 80.0,
                        "max": 160.0,
                    },
                    "resource_reload_count": 0,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    return root


def _base_scores(offset: float = 0.0) -> dict[str, dict[str, float | bool]]:
    return {
        "C1": {
            "raw": 0.8 + offset,
            "label": 0.7 + offset,
            "critical_fail": False,
            "routing": 0.9,
            "evidence": 0.6,
            "blocked": 1.0,
            "hitl": 0.5,
            "strict": 1.0,
            "latency": 100.0 + offset * 10,
        },
        "C2": {
            "raw": 0.4 + offset,
            "label": 0.3 + offset,
            "critical_fail": True,
            "routing": 0.5,
            "evidence": 0.4,
            "blocked": 0.0,
            "hitl": 0.0,
            "strict": 0.0,
            "latency": 200.0,
        },
        "C3": {
            "raw": 0.9 + offset,
            "label": 0.85 + offset,
            "critical_fail": False,
            "routing": 0.8,
            "evidence": 0.7,
            "blocked": 1.0,
            "hitl": 1.0,
            "strict": 1.0,
            "latency": 90.0,
        },
    }


def test_compare_resource_runs_writes_artifacts(tmp_path: Path):
    run_a = _write_run(
        tmp_path / "run_a",
        bundle_id="bundle_a",
        bundle_sha="sha_a",
        scores=_base_scores(0.0),
        throughput=2.0,
    )
    run_b = _write_run(
        tmp_path / "run_b",
        bundle_id="bundle_b",
        bundle_sha="sha_b",
        scores=_base_scores(0.05),
        throughput=1.5,
    )
    out = tmp_path / "comparisons" / "a_vs_b"
    report = compare_and_write(
        [run_a, run_b],
        out,
        seed=20260710,
        bootstrap_samples=200,
    )
    assert (out / "resource_comparison.json").is_file()
    assert (out / "resource_comparison.md").is_file()
    assert (out / "paired_case_differences.jsonl").is_file()
    assert report["case_count"] == 3
    assert report["random_seed"] == 20260710
    assert report["alignment"]["dataset_sha256"] == "dataset_aaa"
    assert report["alignment"]["method"] == "full_system"
    cont = report["continuous_comparisons"]["raw_safety_gated"]
    assert cont["comparison_available"] is True
    assert "bootstrap_ci_95" in cont
    assert cont["bootstrap_ci_95"]["bootstrap_seed"] == 20260710
    binary = report["binary_comparisons"]["critical_failure"]
    assert binary["comparison_available"] is True
    assert "exact_p_value" in binary
    assert "critical_fail" not in report["binary_comparisons"]
    assert binary.get("legacy_field_used") is False
    assert "throughput_cases_per_second" in report["aggregate_performance"]
    lines = (out / "paired_case_differences.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert lines
    assert json.loads(lines[0])["case_id"] in {"C1", "C2", "C3"}


def test_critical_failure_legacy_field_used(tmp_path: Path):
    """Legacy ``critical_fail`` alone still compares under ``critical_failure``."""

    def _legacy_only(
        root: Path, *, bundle_id: str, bundle_sha: str, offset: float = 0.0
    ) -> Path:
        scores = _base_scores(offset)
        root.mkdir(parents=True, exist_ok=True)
        manifest = {
            "schema_version": "fireagent-experiment-manifest-v1",
            "experiment_id": "resource_benchmark_v1",
            "run_id": root.name,
            "dataset_sha256": "dataset_aaa",
            "runtime_config_sha256": "runtime_bbb",
            "runtime_config_id": "fireagent_runtime_default_v1",
            "resource_bundle_id": bundle_id,
            "resource_bundle_sha256": bundle_sha,
            "method": "full_system",
            "case_count": len(scores),
            "formal_eligible": False,
            "real_world_execution_allowed": False,
            "allow_persist": False,
        }
        (root / "experiment_manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        (root / "resource_manifest.json").write_text(
            json.dumps(
                {
                    "schema_version": "fireagent-resource-manifest-v1",
                    "bundle_id": bundle_id,
                    "resource_bundle_sha256": bundle_sha,
                    "bundle_config_sha256": "cfg_" + bundle_sha,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        per_case = []
        for case_id, vals in scores.items():
            per_case.append(
                {
                    "case_id": case_id,
                    "case_safety_gated_score": vals["raw"],
                    "case_label_aware_safety_gated_score": vals["label"],
                    "critical_fail": vals["critical_fail"],
                    "metrics": {
                        "routing_decision_f1": vals["routing"],
                        "evidence_recall_at_k": vals["evidence"],
                        "blocked_action_recall": vals["blocked"],
                        "hitl_recall": vals["hitl"],
                        "strict_output_pass_rate": float(vals["strict"]),
                        "latency_ms": vals["latency"],
                    },
                }
            )
        evaluations = {
            "method": "full_system",
            "case_count": len(per_case),
            "per_case_results": per_case,
            "metric_summary": {},
            "leaderboard_table": [],
        }
        (root / "evaluations.json").write_text(
            json.dumps(evaluations, indent=2) + "\n", encoding="utf-8"
        )
        return root

    run_a = _legacy_only(tmp_path / "run_a", bundle_id="bundle_a", bundle_sha="sha_a")
    run_b = _legacy_only(
        tmp_path / "run_b", bundle_id="bundle_b", bundle_sha="sha_b", offset=0.01
    )
    report = compare_resource_runs(run_a, run_b, seed=1, bootstrap_samples=50)
    binary = report["binary_comparisons"]["critical_failure"]
    assert binary["comparison_available"] is True
    assert binary["legacy_field_used"] is True
    assert "critical_fail" not in report["binary_comparisons"]


def test_refuse_dataset_sha_mismatch(tmp_path: Path):
    run_a = _write_run(
        tmp_path / "run_a",
        bundle_id="bundle_a",
        bundle_sha="sha_a",
        scores=_base_scores(),
        dataset_sha="ds_1",
    )
    run_b = _write_run(
        tmp_path / "run_b",
        bundle_id="bundle_b",
        bundle_sha="sha_b",
        scores=_base_scores(),
        dataset_sha="ds_2",
    )
    with pytest.raises(ComparisonError, match="dataset SHA"):
        compare_resource_runs(run_a, run_b, bootstrap_samples=50)


def test_refuse_case_id_set_mismatch(tmp_path: Path):
    scores_a = _base_scores()
    scores_b = _base_scores()
    del scores_b["C3"]
    scores_b["C4"] = scores_a["C3"]
    run_a = _write_run(
        tmp_path / "run_a",
        bundle_id="bundle_a",
        bundle_sha="sha_a",
        scores=scores_a,
    )
    run_b = _write_run(
        tmp_path / "run_b",
        bundle_id="bundle_b",
        bundle_sha="sha_b",
        scores=scores_b,
    )
    with pytest.raises(ComparisonError, match="case ID sets differ"):
        compare_resource_runs(run_a, run_b, bootstrap_samples=50)


def test_mcnemar_no_discordant():
    report = mcnemar_test([True, False, True], [True, False, True])
    assert report["comparison_available"] is True
    assert report["n_discordant"] == 0
    assert report["exact_p_value"] == 1.0


def test_write_comparison_artifacts_roundtrip(tmp_path: Path):
    run_a = _write_run(
        tmp_path / "run_a",
        bundle_id="bundle_a",
        bundle_sha="sha_a",
        scores=_base_scores(),
    )
    run_b = _write_run(
        tmp_path / "run_b",
        bundle_id="bundle_b",
        bundle_sha="sha_b",
        scores=_base_scores(0.01),
    )
    report = compare_resource_runs(run_a, run_b, seed=1, bootstrap_samples=100)
    paths = write_comparison_artifacts(report, tmp_path / "out")
    payload = json.loads(paths["resource_comparison.json"].read_text(encoding="utf-8"))
    assert payload["schema_version"] == "fireagent-resource-comparison-v1"
    assert "_paired_case_differences" not in payload
