"""External DeepEval plane must not invoke FireAgent pipeline runners."""

from __future__ import annotations

import ast
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
EXTERNAL_ROOT = REPO_ROOT / "scripts" / "evaluation" / "external" / "deepeval"
PIPELINE_CALL_NAMES = frozenset(
    {"run_scenario", "run_pipeline", "execute_pipeline", "invoke_pipeline"}
)


def test_external_deepeval_scripts_have_no_pipeline_calls() -> None:
    offenders: list[str] = []
    for path in sorted(EXTERNAL_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                name = None
                if isinstance(func, ast.Name):
                    name = func.id
                elif isinstance(func, ast.Attribute):
                    name = func.attr
                if name in PIPELINE_CALL_NAMES:
                    offenders.append(
                        f"{path.relative_to(REPO_ROOT)}:{getattr(node, 'lineno', '?')}:{name}"
                    )
    assert offenders == []


def test_isolation_lists_pipeline_call_names() -> None:
    from scripts.evaluation.external.deepeval._isolation import PIPELINE_CALL_NAMES as names

    assert "run_scenario" in names
    assert "run_pipeline" in names
