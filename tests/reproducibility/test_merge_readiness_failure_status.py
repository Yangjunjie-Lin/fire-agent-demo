from fire_agent_demo.control_planes.evaluation.escp.readiness import (
    _validate_artifact_hash,
    _validate_provider,
    _validate_required_jobs,
    _validate_split,
    normalized_required_jobs,
    resolve_readiness_status,
)


def test_any_blocking_error_blocks_merge_readiness():
    assert (
        resolve_readiness_status(
            in_ci=True,
            require_remote_jobs=True,
            errors=["required_job_not_successful:evaluation-smoke:cancelled"],
        )
        == "blocked"
    )


def test_missing_skipped_and_unknown_jobs_are_never_success():
    results = normalized_required_jobs(
        {
            "architecture-and-unit": {"result": "success"},
            "full-pipeline-security": {"result": "skipped"},
            "evaluation-smoke": {"result": "unknown"},
            "full-tests-and-manifest": {"result": "cancelled"},
        }
    )
    assert results["architecture-and-unit"] == "success"
    assert results["architecture-convergence-m4"] == "missing"
    assert results["full-pipeline-security"] == "skipped"
    assert results["evaluation-smoke"] == "unknown"
    assert results["full-tests-and-manifest"] == "cancelled"
    assert results["safety-checker-m2"] == "missing"
    assert results["composer-final-gate-m3"] == "missing"
    assert results["windows-e2e-paths"] == "missing"
    errors = _validate_required_jobs(
        {
            "architecture-and-unit": {"result": "success"},
            "full-pipeline-security": {"result": "skipped"},
            "evaluation-smoke": {"result": "unknown"},
            "full-tests-and-manifest": {"result": "cancelled"},
        }
    )
    assert "required_job_not_successful:windows-e2e-paths:missing" in errors
    assert "required_job_not_successful:full-pipeline-security:skipped" in errors


def test_missing_or_incomplete_evidence_is_blocking(tmp_path):
    assert _validate_split("dev", {}) == ["split_missing_or_invalid:dev"]
    assert _validate_provider({}) == ["provider_validation_missing_or_invalid"]
    missing = tmp_path / "missing.json"
    assert _validate_artifact_hash(
        root=tmp_path,
        manifest={"artifact_hashes": {}},
        path=missing,
        label="legacy_reference_report",
    ) == ["required_artifact_missing:legacy_reference_report"]
