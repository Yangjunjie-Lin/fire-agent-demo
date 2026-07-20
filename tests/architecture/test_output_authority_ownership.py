"""Authority ownership gates for Proof-Carrying Output Assurance."""

from __future__ import annotations

import ast
from pathlib import Path

from fire_agent_demo.shared.paths import REPO_ROOT


COMPOSER_ROOT = (
    REPO_ROOT / "src/fire_agent_demo/runtime/stages/output/composer"
).resolve()
FINAL_GATE_ROOT = (
    REPO_ROOT / "src/fire_agent_demo/runtime/stages/output/final_gate"
).resolve()
CONTRACTS_ROOT = (
    REPO_ROOT / "src/fire_agent_demo/runtime/stages/output/contracts"
).resolve()


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def test_composer_does_not_import_final_gate() -> None:
    offenders = []
    for path in COMPOSER_ROOT.rglob("*.py"):
        for name in _imports(path):
            if "final_gate" in name:
                offenders.append(f"{path}:{name}")
    assert offenders == []
    assert len(offenders) == 0


def test_release_status_owned_by_final_gate_only() -> None:
    outside = []
    for path in (REPO_ROOT / "src/fire_agent_demo/runtime/stages/output").rglob("*.py"):
        if FINAL_GATE_ROOT in path.parents or path.parent == FINAL_GATE_ROOT:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.name in {
                    "ReleaseStatus",
                    "classify_release_status",
                    "select_visible_content_units",
                }:
                    outside.append(f"{path}:{node.name}")
    assert outside == []


def test_contracts_do_not_classify_or_render() -> None:
    offenders = []
    for path in CONTRACTS_ROOT.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name in {
                    "classify_release_status",
                    "select_visible_content_units",
                    "render_from_plan",
                    "apply_final_gate",
                }:
                    offenders.append(f"{path}:{node.name}")
    assert offenders == []
