"""Deprecated import registry and shim warning checks."""

from __future__ import annotations

import ast
import importlib
import warnings

import yaml

from fire_agent_demo.shared.paths import REPO_ROOT


def test_deprecated_import_registry_entries_are_importable() -> None:
    registry = yaml.safe_load(
        (REPO_ROOT / "configs/architecture/deprecated_imports_v1.yaml").read_text(
            encoding="utf-8"
        )
    )
    for item in registry["imports"]:
        importlib.import_module(item["canonical_import"].split(",")[0].strip())


def test_shim_modules_do_not_define_business_functions() -> None:
    forbidden = {
        "classify_release_status",
        "select_visible_content_units",
        "run_safety_checker",
        "run_escp",
        "apply_final_gate",
    }
    shim_roots = [
        REPO_ROOT / "src/fire_agent_demo/agent",
        REPO_ROOT / "src/fire_agent_demo/composition",
        REPO_ROOT / "src/fire_agent_demo/pipeline",
    ]
    for root in shim_roots:
        for path in root.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, ast.FunctionDef) and node.name in forbidden:
                    raise AssertionError(f"shim defines {node.name} in {path}")


def test_espc_legacy_spelling_emits_warning() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        importlib.invalidate_caches()
        if "fire_agent_demo.agent.espc" in list(importlib.sys.modules):
            del importlib.sys.modules["fire_agent_demo.agent.espc"]
        importlib.import_module("fire_agent_demo.agent.espc")
        assert any(issubclass(w.category, DeprecationWarning) for w in caught)
