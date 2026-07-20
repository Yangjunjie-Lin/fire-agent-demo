from __future__ import annotations

import ast
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[4]
RUNTIME_ROOTS = ("pipeline", "agent", "safety", "composition")


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    return imports


def test_runtime_does_not_import_deepeval_external_evaluator() -> None:
    offenders: list[str] = []
    for root_name in RUNTIME_ROOTS:
        root = REPO_ROOT / "src/fire_agent_demo" / root_name
        if not root.exists():
            continue
        for path in root.rglob("*.py"):
            for imported in _imports(path):
                if imported == "deepeval" or imported.startswith("deepeval.") or "evaluation.external.deepeval_v1" in imported:
                    offenders.append(f"{path.relative_to(REPO_ROOT)}: {imported}")
    assert not offenders


def test_external_evaluator_does_not_import_or_execute_pipeline() -> None:
    root = REPO_ROOT / "src/fire_agent_demo/evaluation/external/deepeval_v1"
    forbidden = (
        "fire_agent_demo.runtime.pipeline",
        "fire_agent_demo.agent",
        "fire_agent_demo.safety",
        "fire_agent_demo.runtime.stages.output.composer",
    )
    offenders = [
        f"{path.relative_to(REPO_ROOT)}: {imported}"
        for path in root.rglob("*.py")
        for imported in _imports(path)
        if imported.startswith(forbidden)
    ]
    assert not offenders


def test_only_shared_transport_imports_provider_sdk() -> None:
    from fire_agent_demo.runtime.contracts.architecture_boundary import ALLOWED_PROVIDER_IMPORT_PATHS

    assert ALLOWED_PROVIDER_IMPORT_PATHS == {
        "src/fire_agent_demo/shared/llm/client.py",
        "src/fire_agent_demo/shared/llm/probe.py",
    }


def test_prediction_generation_has_no_gold_builder_import() -> None:
    paths = [
        REPO_ROOT / "scripts/evaluation/external/export_fireagent_predictions.py",
        REPO_ROOT / "scripts/evaluation/external/import_external_baseline.py",
    ]
    for path in paths:
        imports = _imports(path)
        assert not any("expected_output_builder" in item for item in imports)
    adapter_imports = _imports(
        REPO_ROOT
        / "src/fire_agent_demo/control_planes/evaluation/external/deepeval_v1/adapter.py"
    )
    assert not any("expected_output_builder" in item for item in adapter_imports)


def test_ci_and_real_judge_workflows_disable_deepeval_telemetry() -> None:
    for relative in (
        ".github/workflows/python-tests.yml",
        ".github/workflows/deepeval-external-real-judge.yml",
    ):
        text = (REPO_ROOT / relative).read_text(encoding="utf-8")
        assert 'DEEPEVAL_TELEMETRY_OPT_OUT: "1"' in text
        assert 'ERROR_REPORTING: "0"' in text


def test_real_judge_is_manual_paid_only_and_uses_separate_credentials() -> None:
    text = (
        REPO_ROOT / ".github/workflows/deepeval-external-real-judge.yml"
    ).read_text(encoding="utf-8")
    assert "workflow_dispatch:" in text
    assert "pull_request:" not in text
    assert "if: ${{ inputs.confirm_paid_run }}" in text
    assert "--judge-adapter" in text
    assert "--judge-provider-id" in text
    assert "DEEPEVAL_JUDGE_API_KEY" in text
    assert 'LLM_API_KEY: ""' in text
