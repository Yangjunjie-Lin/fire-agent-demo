from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3] / "src" / "fire_agent_demo" / "research" / "a_cham_cccs"


def test_research_package_has_no_online_runtime_or_network_imports():
    forbidden = {
        "fire_agent_demo.runtime",
        "openai",
        "requests",
        "httpx",
        "sqlite3",
    }
    findings = []
    for path in ROOT.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            else:
                continue
            for module in modules:
                if module in forbidden or any(module.startswith(f"{item}.") for item in forbidden):
                    findings.append(f"{path}:{module}")
    assert findings == []

