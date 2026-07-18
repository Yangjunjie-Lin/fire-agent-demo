from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/python-tests.yml"


def _strings(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def test_workflow_runtime_paths_are_under_generated_output_root():
    payload = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    values = list(_strings(payload))
    referenced = {
        token.strip()
        for value in values
        for token in value.splitlines()
        if token.strip().startswith("outputs/escp_integration/")
    }
    assert referenced
    assert all(path.startswith("outputs/escp_integration/") for path in referenced)
    assert not any("artifacts/espc_" in path for path in referenced)
    assert not any("outputs/escp_completion" in path for path in referenced)


def test_each_uploaded_evaluation_filename_has_a_generator_reference():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    scripts = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (ROOT / "scripts/evaluation/escp").glob("*.py")
    )
    filenames = {
        Path(line.strip()).name
        for line in workflow.splitlines()
        if line.strip().startswith("outputs/escp_integration/evaluation/")
        and line.strip().endswith(".json")
    }
    assert filenames
    assert all(
        filename in scripts
        or (
            filename in {"dev_metrics.json", "seed_curated_metrics.json", "challenge_metrics.json"}
            and "{split}_metrics.json" in scripts
        )
        for filename in filenames
    )


def test_full_test_job_resolves_checkout_metadata_before_pytest():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    metadata = workflow.index("- name: Resolve checkout metadata")
    pytest = workflow.index("- name: Run complete pytest and generate current-source JUnit")
    assert metadata < pytest
    for name in (
        "CHECKOUT_COMMIT_SHA",
        "HEAD_BRANCH_SHA",
        "BASE_BRANCH_SHA",
        "TARGET_BRANCH_SHA",
        "CHECKOUT_MODE",
    ):
        assert name in workflow
    for argument in (
        "--source-commit \"$CHECKOUT_COMMIT_SHA\"",
        "--checkout-commit-sha \"$CHECKOUT_COMMIT_SHA\"",
        "--head-branch-sha \"$HEAD_BRANCH_SHA\"",
        "--base-branch-sha \"$BASE_BRANCH_SHA\"",
        "--target-branch-sha \"$TARGET_BRANCH_SHA\"",
        "--checkout-mode \"$CHECKOUT_MODE\"",
    ):
        assert argument in workflow


def test_traceability_artifact_does_not_duplicate_evaluation_outputs():
    payload = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = payload["jobs"]["full-tests-and-manifest"]["steps"]
    upload = next(
        step
        for step in steps
        if step.get("name") == "Upload fresh JUnit, manifest, hash and summary"
    )
    paths = upload["with"]["path"].splitlines()
    assert "outputs/escp_integration/testing/" in paths
    assert "outputs/escp_integration/manifests/" in paths
    assert (
        "outputs/escp_integration/audit/legacy_reference_report.json" in paths
    )
    assert "outputs/escp_integration/evaluation/" not in paths


def test_merge_readiness_depends_on_every_required_job():
    payload = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert set(payload["jobs"]["merge-readiness"]["needs"]) == {
        "architecture-and-unit",
        "architecture-convergence-m4",
        "full-pipeline-security",
        "evaluation-smoke",
            "full-tests-and-manifest",
            "safety-checker-m2",
            "composer-final-gate-m3",
            "windows-e2e-paths",
        }
