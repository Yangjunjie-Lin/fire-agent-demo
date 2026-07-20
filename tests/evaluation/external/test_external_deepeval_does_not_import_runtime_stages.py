"""External DeepEval plane must not import runtime stage packages."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from scripts.evaluation.external.deepeval._isolation import refuse_forbidden_imports


REPO_ROOT = Path(__file__).resolve().parents[3]
EXTERNAL_ROOT = REPO_ROOT / "scripts" / "evaluation" / "external" / "deepeval"
FORBIDDEN_PREFIXES = (
    "fire_agent_demo.runtime.stages",
    "fire_agent_demo.runtime.pipeline",
    "fire_agent_demo.control_planes.scenario_runner",
    "fire_agent_demo.scenario_runner",
)


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def test_external_scripts_do_not_import_runtime_stages() -> None:
    offenders: list[str] = []
    for path in sorted(EXTERNAL_ROOT.rglob("*.py")):
        for imported in _imports(path):
            if any(
                imported == prefix or imported.startswith(f"{prefix}.")
                for prefix in FORBIDDEN_PREFIXES
            ):
                offenders.append(f"{path.relative_to(REPO_ROOT)}: {imported}")
    assert offenders == []


def test_refuse_forbidden_imports_rejects_loaded_runtime_stage(monkeypatch) -> None:
    import sys

    # Isolate from other suites that may already have loaded pipeline modules.
    preserved = {
        name: module
        for name, module in list(sys.modules.items())
        if name.startswith("fire_agent_demo.runtime.")
        or name.startswith("fire_agent_demo.control_planes.scenario_runner")
        or name.startswith("fire_agent_demo.scenario_runner")
    }
    for name in preserved:
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setitem(
        sys.modules,
        "fire_agent_demo.runtime.stages.decision.agent_brain",
        object(),
    )
    with pytest.raises(RuntimeError, match="external_deepeval_isolation_violation"):
        refuse_forbidden_imports()
    # Restore modules so later tests are unaffected if monkeypatch teardown order varies.
    for name, module in preserved.items():
        sys.modules.setdefault(name, module)
