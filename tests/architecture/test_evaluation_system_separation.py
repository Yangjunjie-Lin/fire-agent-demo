"""Architecture tests for three-plane evaluation/testing separation."""

from __future__ import annotations

from pathlib import Path

from scripts.maintenance.check_evaluation_architecture import build_report


REPO_ROOT = Path(__file__).resolve().parents[2]

REQUIRED_ZERO_METRICS = (
    "component_assurance_imports_internal_evaluation_count",
    "component_assurance_imports_external_deepeval_count",
    "internal_evaluation_imports_external_deepeval_count",
    "internal_evaluation_imports_deepeval_library_count",
    "internal_evaluation_reads_deepeval_credentials_count",
    "external_deepeval_imports_scenario_runner_count",
    "external_deepeval_imports_runtime_stage_count",
    "external_deepeval_reads_agent_credentials_count",
    "external_deepeval_pipeline_execution_count",
    "mutable_artifact_cross_write_count",
    "shared_runner_count",
    "shared_metric_implementation_count",
    "shared_workflow_job_count",
)


def test_evaluation_architecture_gate_is_clean() -> None:
    report = build_report()
    failures = {
        key: report["metrics"][key]
        for key in REQUIRED_ZERO_METRICS
        if report["metrics"].get(key, 0) != 0
    }
    assert failures == {}, report["findings"]


def test_canonical_entrypoints_exist() -> None:
    required = (
        "scripts/testing/run_component_assurance.py",
        "scripts/evaluation/internal/run_internal_system_evaluation.py",
        "scripts/evaluation/external/deepeval/run_external_deepeval.py",
        "scripts/maintenance/check_evaluation_architecture.py",
        "configs/testing/component_assurance_v1.yaml",
        "configs/evaluation/internal_system_evaluation_v1.yaml",
        "configs/evaluation/external_deepeval_v1.yaml",
        "configs/testing/evaluation_plane_ownership_v1.yaml",
    )
    missing = [path for path in required if not (REPO_ROOT / path).is_file()]
    assert missing == []


def test_live_models_shim_rejects_deepeval_forwarding() -> None:
    from scripts.evaluation.live_models.run_live_model_evaluation import main

    try:
        main(["run-deepeval", "--help"])
    except RuntimeError as exc:
        assert "external" in str(exc).lower() or "run_external_deepeval" in str(exc)
    else:
        raise AssertionError("expected RuntimeError for run-deepeval on unified shim")
