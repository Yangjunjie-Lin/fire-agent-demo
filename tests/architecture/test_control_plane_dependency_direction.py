"""Control-plane dependency direction gates."""

from __future__ import annotations

import ast
from pathlib import Path

from fire_agent_demo.shared.paths import REPO_ROOT


EVAL_ROOT = REPO_ROOT / "src/fire_agent_demo/control_planes/evaluation"
SCRIPT_EVAL = REPO_ROOT / "scripts/evaluation"


def _test_imports(root: Path) -> list[str]:
    offenders: list[str] = []
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [str(node.module or "")]
            else:
                continue
            if any(name == "tests" or name.startswith("tests.") for name in names):
                offenders.append(path.relative_to(REPO_ROOT).as_posix())
    return sorted(set(offenders))


def test_control_plane_evaluation_does_not_import_tests() -> None:
    assert _test_imports(EVAL_ROOT) == []


def test_assurance_scripts_do_not_import_tests() -> None:
    assert _test_imports(SCRIPT_EVAL / "assurance") == []
