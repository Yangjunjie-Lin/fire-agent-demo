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
