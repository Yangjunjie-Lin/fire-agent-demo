"""Repository structure contracts after legacy removal."""

from __future__ import annotations

import ast
from pathlib import Path

from fire_agent_demo.shared.paths import REPO_ROOT

FORBIDDEN_PATHS = [
    "scripts/_core_pipeline.py",
    "scripts/evaluation/legacy",
    "scripts/evaluation/reproduce_paper_artifacts.py",
    "scripts/integration/03_run_layer3_full_pipeline.py",
    "scripts/evaluation/fireagent_bench/run_external_holdout_test.py",
    "scripts/evaluation/fireagent_bench/converters",
    "src/fire_agent_demo/agent/semantic_adapter.py",
    "src/fire_agent_demo/agent/supervisor.py",
    "src/fire_agent_demo/safe_router/semantic_adapter.py",
    "src/fire_agent_demo/safe_router/llm_input_interpreter.py",
    "src/fire_agent_demo/llm/briefing_generator.py",
]

REQUIRED_PATHS = [
    "scripts/run_scenario.py",
    "src/fire_agent_demo/runtime/pipeline/orchestrator.py",
    "src/fire_agent_demo/control_planes/scenario_runner",
    "src/fire_agent_demo/runtime/stages/input/canonicalizer.py",
    "src/fire_agent_demo/runtime/stages/output/composer/briefing_builder.py",
    "src/fire_agent_demo/runtime/pipeline/supervisor.py",
    "src/fire_agent_demo/runtime/contracts/invariants.py",
    "src/fire_agent_demo/control_planes/evaluation/fireagent_bench",
    "src/fire_agent_demo/control_planes/evaluation/freeze",
    "docs/zh-CN/01-系统架构.md",
]

FORBIDDEN_IMPORT_SUBSTRINGS = (
    "from _core_pipeline",
    "import _core_pipeline",
    "scripts._core_pipeline",
    "fire_agent_demo.agent.supervisor",
    "fire_agent_demo.agent.semantic_adapter",
)

SCAN_ROOTS = ("src", "scripts", "tests")


def test_forbidden_paths_absent() -> None:
    for relative in FORBIDDEN_PATHS:
        assert not (REPO_ROOT / relative).exists(), f"forbidden path exists: {relative}"


def test_required_paths_present() -> None:
    for relative in REQUIRED_PATHS:
        assert (REPO_ROOT / relative).exists(), f"required path missing: {relative}"


def test_canonical_imports() -> None:
    from fire_agent_demo.runtime.stages.input import canonicalize_input
    from fire_agent_demo.runtime.pipeline import PipelineSupervisor, run_full_pipeline
    from fire_agent_demo.runtime.stages.routing import build_routing_plan

    assert callable(run_full_pipeline)
    assert callable(canonicalize_input)
    assert callable(build_routing_plan)
    assert PipelineSupervisor.__name__ == "PipelineSupervisor"


def _python_files() -> list[Path]:
    files: list[Path] = []
    for root_name in SCAN_ROOTS:
        root = REPO_ROOT / root_name
        if not root.is_dir():
            continue
        files.extend(path for path in root.rglob("*.py") if path.is_file())
    return files


def test_no_forbidden_import_strings() -> None:
    # Allow this contract file to mention forbidden strings as literals under test.
    self_path = Path(__file__).resolve()
    offenders: list[str] = []
    for path in _python_files():
        if path.resolve() == self_path:
            continue
        text = path.read_text(encoding="utf-8")
        for needle in FORBIDDEN_IMPORT_SUBSTRINGS:
            if needle in text:
                # Ignore comments that only document removal in structure tests helpers.
                for line in text.splitlines():
                    if needle in line and not line.strip().startswith("#"):
                        # AST-check: skip if only appears inside this file's string constants
                        # used for documentation of forbidden paths — still fail for real imports.
                        offenders.append(f"{path.relative_to(REPO_ROOT)}: {needle}")
                        break
    # Filter false positives from this test's own mirrored copies if any.
    real = []
    for item in offenders:
        rel = item.split(":", 1)[0]
        if rel.replace("\\", "/") == "tests/test_repository_structure.py":
            continue
        real.append(item)
    assert not real, "forbidden import residues:\n" + "\n".join(real)


def test_no_forbidden_ast_imports() -> None:
    self_path = Path(__file__).resolve()
    bad: list[str] = []
    for path in _python_files():
        if path.resolve() == self_path:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    name = alias.name
                    if name == "_core_pipeline" or name.startswith("scripts._core_pipeline"):
                        bad.append(f"{path}: import {name}")
                    if name.startswith("fire_agent_demo.agent.supervisor"):
                        bad.append(f"{path}: import {name}")
                    if name.startswith("fire_agent_demo.agent.semantic_adapter"):
                        bad.append(f"{path}: import {name}")
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if module in {"_core_pipeline", "scripts._core_pipeline"} or module.startswith(
                    "scripts._core_pipeline"
                ):
                    bad.append(f"{path}: from {module}")
                if module.startswith("fire_agent_demo.agent.supervisor"):
                    bad.append(f"{path}: from {module}")
                if module.startswith("fire_agent_demo.agent.semantic_adapter"):
                    bad.append(f"{path}: from {module}")
    assert not bad, "forbidden AST imports:\n" + "\n".join(bad)
