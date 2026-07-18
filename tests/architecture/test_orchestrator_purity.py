"""Orchestrator purity gate."""

from __future__ import annotations

import ast

from fire_agent_demo.shared.paths import REPO_ROOT


def test_orchestrator_has_no_sys_path_mutation() -> None:
    path = REPO_ROOT / "src/fire_agent_demo/runtime/pipeline/orchestrator.py"
    source = path.read_text(encoding="utf-8")
    assert "sys.path" not in source
    tree = ast.parse(source)
    names = [
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    # Keep orchestrator focused on pipeline orchestration entrypoints.
    unexpected = [
        name
        for name in names
        if name
        not in {
            "run_full_pipeline",
            "run_pipeline",
            "run_selected_stages",
            "build_pipeline_context",
            "run_stage",
            "main",
        }
        and not name.startswith("_")
    ]
    assert unexpected == []
