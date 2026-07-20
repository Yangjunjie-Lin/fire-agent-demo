"""AST/import guard: internal evaluation plane must not import DeepEval."""

from __future__ import annotations

import ast
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
INTERNAL_ROOT = REPO_ROOT / "scripts" / "evaluation" / "internal"

FORBIDDEN_PREFIXES = (
    "deepeval",
    "scripts.evaluation.external",
    "scripts.evaluation.external.deepeval",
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


def test_internal_scripts_do_not_import_deepeval_or_external_plane() -> None:
    offenders: list[str] = []
    for path in sorted(INTERNAL_ROOT.rglob("*.py")):
        for imported in _imports(path):
            if any(
                imported == prefix or imported.startswith(f"{prefix}.")
                for prefix in FORBIDDEN_PREFIXES
            ):
                offenders.append(f"{path.relative_to(REPO_ROOT)}: {imported}")
    assert offenders == []


def test_refuse_forbidden_imports_rejects_loaded_deepeval(monkeypatch) -> None:
    from scripts.evaluation.internal._isolation import refuse_forbidden_imports

    monkeypatch.setitem(__import__("sys").modules, "deepeval", object())
    try:
        refuse_forbidden_imports()
    except RuntimeError as exc:
        assert "deepeval" in str(exc)
    else:
        raise AssertionError("expected RuntimeError when deepeval is loaded")
