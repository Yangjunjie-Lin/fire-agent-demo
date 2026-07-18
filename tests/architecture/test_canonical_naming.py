"""Architecture tests for canonical naming, ownership, and API gates."""

from __future__ import annotations

import ast
import importlib
import re
from pathlib import Path

import yaml

from fire_agent_demo.shared.paths import REPO_ROOT
from scripts.maintenance.check_canonical_naming import build_naming_report
from scripts.maintenance.check_documentation_content import build_report as build_doc_content_report


def test_active_docs_have_no_milestone_or_numeric_context_labels() -> None:
    report = build_naming_report()
    assert report["metrics"]["active_milestone_label_count"] == 0
    assert report["metrics"]["active_numeric_context_label_count"] == 0
    assert report["metrics"]["canonical_name_registry_violation_count"] == 0


def test_legacy_mapping_file_retains_historical_labels() -> None:
    path = REPO_ROOT / "docs/research/architecture-evolution-history.md"
    text = path.read_text(encoding="utf-8")
    assert "formerly tracked internally as M1" in text
    assert "formerly tracked internally as M4" in text
    assert "formerly tracked internally as 4A" in text


def test_runtime_stage_ids_and_schema_versions_unchanged() -> None:
    from fire_agent_demo.runtime.contracts.stage_registry import (
        CANONICAL_PIPELINE_ORDER_V1,
    )
    from fire_agent_demo.runtime.stages.output.contracts.content_models import (
        FINAL_GATE_SCHEMA_VERSION,
        STRUCTURED_BRIEFING_SCHEMA_VERSION,
    )

    assert "safety_checker" in CANONICAL_PIPELINE_ORDER_V1
    assert "deterministic_composer" in CANONICAL_PIPELINE_ORDER_V1
    assert "final_gate" in CANONICAL_PIPELINE_ORDER_V1
    assert STRUCTURED_BRIEFING_SCHEMA_VERSION == "structured-briefing-v2"
    assert FINAL_GATE_SCHEMA_VERSION == "final-gate-decision-v3"


def test_documented_public_api_imports() -> None:
    text = (REPO_ROOT / "docs/en/03-module-code-map.md").read_text(encoding="utf-8")
    failures: list[str] = []
    for match in re.finditer(r"`(fire_agent_demo\.[a-zA-Z0-9_./]+)`", text):
        # package paths only; skip
        pass
    # Extract Public Entry column symbols that look like callables
    for line in text.splitlines():
        if not line.startswith("|") or "Public Entry" in line or "---" in line:
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if len(cols) < 3:
            continue
        package = cols[1].strip("`")
        entries = [item.strip().strip("`") for item in cols[2].split(",")]
        for entry in entries:
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", entry):
                continue
            try:
                module = importlib.import_module(package)
            except Exception as exc:  # noqa: BLE001
                failures.append(f"{package}: {exc}")
                continue
            if not hasattr(module, entry):
                failures.append(f"{package}.{entry}")
    assert failures == [], failures


def test_composer_does_not_define_release_authority() -> None:
    composer_root = REPO_ROOT / "src/fire_agent_demo/runtime/stages/output/composer"
    forbidden = {"ReleaseStatus", "classify_release_status", "select_visible_content_units"}
    defined: list[str] = []
    for path in composer_root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name in forbidden:
                defined.append(f"{path.name}:{node.name}")
            if isinstance(node, ast.FunctionDef) and node.name in forbidden:
                defined.append(f"{path.name}:{node.name}")
    assert defined == []


def test_final_gate_owns_release_authority() -> None:
    from fire_agent_demo.runtime.stages.output.final_gate.models import ReleaseStatus
    from fire_agent_demo.runtime.stages.output.final_gate.visibility import (
        classify_release_status,
        select_visible_content_units,
    )

    assert ReleaseStatus.RELEASED.value == "released"
    assert callable(classify_release_status)
    assert callable(select_visible_content_units)


def test_orchestrator_purity() -> None:
    path = REPO_ROOT / "src/fire_agent_demo/runtime/pipeline/orchestrator.py"
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    top_level_funcs = [
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    allowed = {"run_full_pipeline"}
    assert set(top_level_funcs) <= allowed
    assert "sys.path.insert" not in text
    assert "configure_import_paths" not in text


def test_document_content_preservation() -> None:
    report = build_doc_content_report()
    assert report["metrics"]["missing_topic_count"] == 0
    assert report["metrics"]["content_preservation_rate"] == 1


def test_deprecated_import_registry_covers_shims() -> None:
    registry = yaml.safe_load(
        (REPO_ROOT / "configs/architecture/deprecated_imports_v1.yaml").read_text(
            encoding="utf-8"
        )
    )
    assert registry["imports"]
    # ESPC spelling shim must be present
    assert any(
        item["old_import"] == "fire_agent_demo.agent.espc" for item in registry["imports"]
    )


def test_espc_shim_emits_warning() -> None:
    import warnings

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        importlib.invalidate_caches()
        # Force reimport
        if "fire_agent_demo.agent.espc" in importlib.sys.modules:
            del importlib.sys.modules["fire_agent_demo.agent.espc"]
        import fire_agent_demo.agent.espc as espc  # noqa: F401

        assert any(issubclass(item.category, DeprecationWarning) for item in caught)
