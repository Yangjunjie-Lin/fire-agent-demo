"""Contract tests for performance integrity freeze validator."""

from __future__ import annotations

import json
from pathlib import Path

from fire_agent_demo.control_planes.evaluation.freeze.experiment_manifest_validator import (
    validate_experiment_manifest,
)
from fire_agent_demo.control_planes.evaluation.freeze.performance_integrity_validator import (
    validate_performance_integrity,
)
from fire_agent_demo.control_planes.evaluation.freeze.resource_manifest_validator import (
    validate_resource_manifest,
)
from fire_agent_demo.control_planes.evaluation.freeze.runtime_config_validator import (
    validate_runtime_config_artifacts,
)
from fire_agent_demo.control_planes.evaluation.freeze.validator_runner import run_validators


def _valid_performance(**overrides):
    payload = {
        "case_count": 10,
        "success_count": 9,
        "failure_count": 1,
        "failure_rate": 0.1,
        "wall_clock_seconds": 5.0,
        "total_wall_clock_seconds": 5.0,
        "formal_wall_clock_seconds": 4.5,
        "throughput": {
            "formal_cases_per_second": 2.222222,
            "successful_formal_cases_per_second": 2.0,
            "total_run_cases_per_second": 1.8,
        },
        "throughput_cases_per_second": 2.0,
        "latency_ms": {
            "mean": 100.0,
            "median": 90.0,
            "p50": 90.0,
            "p95": 150.0,
            "p99": 200.0,
            "min": 50.0,
            "max": 220.0,
        },
        "module_latency_ms": {"rule_layer": 10.0, "skipped_module": 0.0},
        "module_call_counts": {"rule_layer": 9, "skipped_module": 0},
        "end_to_end_latency_ms": 220.0,
        "provider_llm_calls": 0,
        "mock_llm_calls": 0,
        "resource_reload_count": 0,
    }
    payload.update(overrides)
    return payload


def test_performance_integrity_passes_on_consistent_metrics():
    report = validate_performance_integrity(_valid_performance())
    assert report["performance_integrity_passed"] is True
    assert report["errors"] == []


def test_performance_integrity_rejects_all_zero_latency():
    report = validate_performance_integrity(
        _valid_performance(
            latency_ms={
                "mean": 0.0,
                "median": 0.0,
                "p50": 0.0,
                "p95": 0.0,
                "p99": 0.0,
                "min": 0.0,
                "max": 0.0,
            }
        )
    )
    assert report["performance_integrity_passed"] is False
    assert any("fixed 0" in err for err in report["errors"])


def test_performance_integrity_rejects_percentile_order():
    report = validate_performance_integrity(
        _valid_performance(
            latency_ms={
                "mean": 100.0,
                "median": 120.0,
                "p50": 120.0,
                "p95": 100.0,
                "p99": 200.0,
                "min": 50.0,
                "max": 220.0,
            }
        )
    )
    assert report["performance_integrity_passed"] is False
    assert any("order violated" in err for err in report["errors"])


def test_performance_integrity_rejects_throughput_mismatch():
    report = validate_performance_integrity(
        _valid_performance(
            throughput={
                "formal_cases_per_second": 10.0,  # expected 10 / 4.5
                "successful_formal_cases_per_second": 2.0,
                "total_run_cases_per_second": 1.8,
            },
        )
    )
    assert report["performance_integrity_passed"] is False
    assert any("throughput.formal_cases_per_second" in err for err in report["errors"])


def test_performance_integrity_rejects_negative_formal_wall():
    report = validate_performance_integrity(
        _valid_performance(formal_wall_clock_seconds=-1.0)
    )
    assert report["performance_integrity_passed"] is False
    assert any("formal_wall_clock_seconds" in err for err in report["errors"])


def test_performance_integrity_rejects_negative_formal_throughput():
    report = validate_performance_integrity(
        _valid_performance(
            throughput={
                "formal_cases_per_second": -1.0,
                "successful_formal_cases_per_second": 2.0,
                "total_run_cases_per_second": 1.8,
            }
        )
    )
    assert report["performance_integrity_passed"] is False
    assert any("throughput.formal_cases_per_second" in err for err in report["errors"])


def test_performance_integrity_rejects_call_count_zero_with_latency():
    report = validate_performance_integrity(
        _valid_performance(
            module_latency_ms={"skipped_module": 5.0},
            module_call_counts={"skipped_module": 0},
        )
    )
    assert report["performance_integrity_passed"] is False
    assert any("call_count=0" in err for err in report["errors"])


def test_performance_integrity_rejects_nonzero_reload():
    report = validate_performance_integrity(
        _valid_performance(resource_reload_count=2)
    )
    assert report["performance_integrity_passed"] is False
    assert any("resource_reload_count" in err for err in report["errors"])


def test_performance_integrity_skips_when_absent():
    report = validate_performance_integrity(path=None)
    assert report["performance_integrity_passed"] is None
    assert report["status"] == "skipped"


def test_performance_integrity_rejects_all_zero_executed_modules():
    report = validate_performance_integrity(
        _valid_performance(
            module_latency_ms={"rule_layer": 0.0, "skipped_module": 0.0},
            module_call_counts={"rule_layer": 9, "skipped_module": 0},
        )
    )
    assert report["performance_integrity_passed"] is False
    assert any("executed module" in err for err in report["errors"])


def test_performance_integrity_rejects_end_to_end_below_max_module():
    report = validate_performance_integrity(
        _valid_performance(
            end_to_end_latency_ms=5.0,
            module_latency_ms={"rule_layer": 10.0, "skipped_module": 0.0},
            latency_ms={
                "mean": 100.0,
                "median": 90.0,
                "p50": 90.0,
                "p95": 150.0,
                "p99": 200.0,
                "min": 50.0,
                "max": 4.0,  # also below module max; e2e field takes precedence
            },
        )
    )
    assert report["performance_integrity_passed"] is False
    assert any("end_to_end" in err for err in report["errors"])


def test_performance_integrity_rejects_negative_module_latency():
    report = validate_performance_integrity(
        _valid_performance(
            module_latency_ms={"rule_layer": -1.0, "skipped_module": 0.0},
        )
    )
    assert report["performance_integrity_passed"] is False
    assert any("< 0" in err for err in report["errors"])


def test_performance_integrity_accepts_percentile_summary_modules():
    report = validate_performance_integrity(
        _valid_performance(
            end_to_end_latency_ms=250.0,
            module_latency_ms={
                "rule_layer": {
                    "mean": 10.0,
                    "p50": 9.0,
                    "p95": 12.0,
                    "p99": 15.0,
                    "max": 20.0,
                },
                "skipped_module": {
                    "mean": 0.0,
                    "p50": 0.0,
                    "p95": 0.0,
                    "p99": 0.0,
                    "max": 0.0,
                },
            },
            module_call_counts={"rule_layer": 9, "skipped_module": 0},
        )
    )
    assert report["performance_integrity_passed"] is True
    assert report["errors"] == []


def test_resource_and_experiment_manifest_validators():
    resource = validate_resource_manifest(
        {
            "schema_version": "fireagent-resource-manifest-v1",
            "bundle_id": "b1",
            "resource_bundle_sha256": "a" * 32,
            "bundle_config_sha256": "b" * 32,
            "real_world_execution_allowed": False,
        }
    )
    assert resource["resource_manifest_validation_passed"] is True

    experiment = validate_experiment_manifest(
        {
            "schema_version": "fireagent-experiment-manifest-v1",
            "experiment_id": "e1",
            "run_id": "r1",
            "dataset_sha256": "d" * 32,
            "resource_bundle_sha256": "a" * 32,
            "runtime_config_sha256": "c" * 32,
            "method": "full_system",
            "formal_eligible": False,
            "real_world_execution_allowed": False,
            "allow_persist": False,
        }
    )
    assert experiment["experiment_manifest_validation_passed"] is True


def test_runtime_config_validator_with_resolved(tmp_path: Path):
    resolved = tmp_path / "runtime_config.resolved.yaml"
    resolved.write_text(
        "\n".join(
            [
                "schema_version: fireagent-runtime-config-v1",
                "config_id: fireagent_runtime_default_v1",
                "execution:",
                "  real_world_execution_allowed: false",
                "  allow_persist: false",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    manifest = {
        "runtime_config_id": "fireagent_runtime_default_v1",
        "runtime_config_sha256": "c" * 32,
    }
    report = validate_runtime_config_artifacts(
        resolved_config_path=resolved,
        experiment_manifest=manifest,
    )
    assert report["runtime_config_validation_passed"] is True


def test_validator_runner_skips_resource_validators_without_evidence(
    tmp_path: Path,
):
    validator_dir = tmp_path / "validators"
    interop_runner = tmp_path / "runner"
    interop_eval = tmp_path / "eval"
    interop_root = tmp_path / "interop"
    interop_runner.mkdir()
    interop_eval.mkdir()
    interop_root.mkdir()
    # Minimal empty manifests so checksum validator fails gracefully but runs.
    (interop_runner / "manifest.json").write_text(
        json.dumps({"source_commit_sha": "abc", "checksums": {}}, indent=2),
        encoding="utf-8",
    )
    (interop_eval / "manifest.json").write_text(
        json.dumps({"source_commit_sha": "abc", "checksums": {}}, indent=2),
        encoding="utf-8",
    )
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({"commit_sha": "abc", "entries": []}), encoding="utf-8")
    summary = tmp_path / "summary.md"
    summary.write_text("# summary\n", encoding="utf-8")
    paper = tmp_path / "paper.md"
    paper.write_text("# paper\n", encoding="utf-8")

    flags, _errors = run_validators(
        validator_dir=validator_dir,
        head_at_start="abc",
        interop_runner=interop_runner,
        interop_eval=interop_eval,
        interop_root=interop_root,
        registry_path=registry,
        summary_path=summary,
        paper_path=paper,
        deterministic_report=None,
        repo_root=tmp_path,
    )
    assert flags["performance_integrity_passed"] is None
    assert flags["resource_manifest_validation_passed"] is None
    assert flags["runtime_config_validation_passed"] is None
    assert flags["experiment_manifest_validation_passed"] is None
    assert (validator_dir / "performance_integrity_validator.json").is_file()


def test_case_metrics_latency_zero_not_treated_as_missing():
    perf = _valid_performance()
    report = validate_performance_integrity(
        perf,
        case_metrics=[
            {"status": "success", "latency_ms": 0.0, "end_to_end_latency_ms": 10.0},
            {"status": "success", "latency_ms": 5.0},
        ],
    )
    assert report["performance_integrity_passed"] is True


def test_case_metrics_all_zero_latency_fails():
    perf = _valid_performance()
    report = validate_performance_integrity(
        perf,
        case_metrics=[
            {"status": "success", "latency_ms": 0.0},
            {"status": "success", "latency_ms": 0.0},
        ],
    )
    assert report["performance_integrity_passed"] is False
    assert any("all fixed 0" in err for err in report["errors"])


def test_case_metrics_latency_zero_prefers_primary_field():
    perf = _valid_performance()
    report = validate_performance_integrity(
        perf,
        case_metrics=[
            {"status": "success", "latency_ms": 0.0, "end_to_end_latency_ms": 10.0},
            {"status": "success", "latency_ms": 8.0},
        ],
    )
    assert report["performance_integrity_passed"] is True


def test_formal_execution_count_zero_preserved():
    perf = _valid_performance(formal_execution_count=0, case_count=10)
    report = validate_performance_integrity(
        perf,
        case_metrics=[{"status": "success", "latency_ms": 5.0}],
    )
    assert report["performance_integrity_passed"] is True


def test_formal_execution_count_none_falls_back_to_case_count():
    perf = _valid_performance(
        case_count=7,
        success_count=7,
        failure_count=0,
        failure_rate=0.0,
    )
    perf.pop("formal_execution_count", None)
    perf.pop("throughput", None)
    perf.pop("throughput_cases_per_second", None)
    report = validate_performance_integrity(perf)
    assert report["performance_integrity_passed"] is True


def test_case_metrics_latency_missing_uses_fallback():
    perf = _valid_performance()
    report = validate_performance_integrity(
        perf,
        case_metrics=[
            {"status": "success", "end_to_end_latency_ms": 12.5},
        ],
    )
    assert report["performance_integrity_passed"] is True

