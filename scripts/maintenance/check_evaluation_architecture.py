#!/usr/bin/env python3
"""Static architecture gate for the three evaluation/testing planes."""

from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path
from typing import Any, Iterable

import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]
OWNERSHIP_CONFIG = (
    REPO_ROOT / "configs" / "testing" / "evaluation_plane_ownership_v1.yaml"
)

COMPONENT_SCRIPT = REPO_ROOT / "scripts" / "testing"
INTERNAL_ROOT = REPO_ROOT / "scripts" / "evaluation" / "internal"
EXTERNAL_ROOT = REPO_ROOT / "scripts" / "evaluation" / "external" / "deepeval"
SHARED_CONTRACTS = (
    REPO_ROOT / "src" / "fire_agent_demo" / "shared" / "evaluation_contracts"
)

COMPONENT_TEST_ROOTS = (
    REPO_ROOT / "tests" / "shared",
    REPO_ROOT / "tests" / "stages",
    REPO_ROOT / "tests" / "architecture",
    REPO_ROOT / "tests" / "security" / "safety",
    REPO_ROOT / "tests" / "security" / "release",
    REPO_ROOT / "tests" / "component_assurance",
)

ISOLATION_FILENAMES = frozenset({"_isolation.py"})

INTERNAL_FORBIDDEN_IMPORT_PREFIXES = (
    "deepeval",
    "scripts.evaluation.external",
    "DeepEvalBaseLLM",
)
EXTERNAL_FORBIDDEN_SCENARIO_PREFIXES = (
    "fire_agent_demo.control_planes.scenario_runner",
    "fire_agent_demo.scenario_runner",
)
EXTERNAL_FORBIDDEN_RUNTIME_PREFIXES = (
    "fire_agent_demo.runtime.stages",
    "fire_agent_demo.runtime.pipeline",
)
PIPELINE_CALL_NAMES = frozenset(
    {"run_scenario", "run_pipeline", "execute_pipeline", "invoke_pipeline"}
)

DEEPEVAL_CRED_RE = re.compile(
    r"""(?:os\.getenv|os\.environ\.get|environ\.get|os\.environ\[)\(\s*['"]DEEPEVAL_JUDGE_"""
)
# Also catch direct environ subscription used as credential source.
DEEPEVAL_CRED_SUB_RE = re.compile(r"""os\.environ\[\s*['"]DEEPEVAL_JUDGE_""")
LLM_CRED_RE = re.compile(
    r"""(?:os\.getenv|os\.environ\.get|environ\.get)\(\s*['"]LLM_API_KEY['"]"""
)
LLM_CRED_SUB_RE = re.compile(r"""os\.environ\[\s*['"]LLM_API_KEY['"]""")

CROSS_WRITE_PATTERNS = {
    "component_assurance": (
        "outputs/evaluation/internal",
        "outputs/evaluation/external",
        "outputs/live_model_evaluation",
    ),
    "internal_system_evaluation": (
        "outputs/testing/component_assurance",
        "outputs/evaluation/external",
    ),
    "external_deepeval": (
        "outputs/testing/component_assurance",
        "outputs/evaluation/internal",
    ),
}


def _python_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    if root.is_file() and root.suffix == ".py":
        return [root]
    return sorted(path for path in root.rglob("*.py") if path.is_file())


def _relative(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def _parse_imports(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:
        return []
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                names.append(node.module)
    return names


def _import_hits(path: Path, prefixes: Iterable[str]) -> list[str]:
    hits: list[str] = []
    for imported in _parse_imports(path):
        for prefix in prefixes:
            if imported == prefix or imported.startswith(f"{prefix}."):
                hits.append(f"{_relative(path)}:{imported}")
                break
    return hits


def _text_hits(path: Path, patterns: tuple[re.Pattern[str], ...]) -> list[str]:
    if path.name in ISOLATION_FILENAMES:
        return []
    text = path.read_text(encoding="utf-8")
    hits: list[str] = []
    for pattern in patterns:
        for match in pattern.finditer(text):
            hits.append(f"{_relative(path)}:{match.group(0)}")
    return hits


def _pipeline_call_hits(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:
        return []
    hits: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = None
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            if name in PIPELINE_CALL_NAMES:
                hits.append(f"{_relative(path)}:{name}")
    return hits


def _cross_write_hits(path: Path, plane: str) -> list[str]:
    text = path.read_text(encoding="utf-8")
    hits: list[str] = []
    for needle in CROSS_WRITE_PATTERNS.get(plane, ()):
        if needle in text:
            # Allow comments that mention forbidden roots in isolation docs.
            for line_no, line in enumerate(text.splitlines(), start=1):
                stripped = line.strip()
                if needle in line and not stripped.startswith("#"):
                    hits.append(f"{_relative(path)}:{line_no}:{needle}")
    return hits


def _module_imports_from_files(files: list[Path]) -> set[str]:
    modules: set[str] = set()
    for path in files:
        for imported in _parse_imports(path):
            if imported.startswith("scripts.evaluation.") or imported.startswith(
                "fire_agent_demo."
            ):
                modules.add(imported)
    return modules


def _owner_for_relative(relative: str, config: dict[str, Any]) -> list[str]:
    owners: list[str] = []
    for plane in config.get("planes") or []:
        for prefix in plane.get("prefixes") or []:
            if relative == prefix.rstrip("/") or relative.startswith(prefix):
                owners.append(str(plane["owner"]))
    for shared in config.get("shared_allowed") or []:
        for prefix in shared.get("prefixes") or []:
            if relative == prefix.rstrip("/") or relative.startswith(prefix):
                owners.append(str(shared["owner"]))
    return owners


def build_report() -> dict[str, Any]:
    config = yaml.safe_load(OWNERSHIP_CONFIG.read_text(encoding="utf-8"))
    findings: dict[str, list[str]] = {
        "component_assurance_imports_internal_evaluation": [],
        "component_assurance_imports_external_deepeval": [],
        "internal_evaluation_imports_external_deepeval": [],
        "internal_evaluation_imports_deepeval_library": [],
        "internal_evaluation_reads_deepeval_credentials": [],
        "external_deepeval_imports_scenario_runner": [],
        "external_deepeval_imports_runtime_stage": [],
        "external_deepeval_reads_agent_credentials": [],
        "external_deepeval_pipeline_execution": [],
        "mutable_artifact_cross_write": [],
        "shared_runner": [],
        "shared_metric_implementation": [],
        "shared_workflow_job": [],
        "ownership_conflicts": [],
    }

    component_files = _python_files(COMPONENT_SCRIPT)
    for root in COMPONENT_TEST_ROOTS:
        component_files.extend(_python_files(root))
    internal_files = _python_files(INTERNAL_ROOT)
    external_files = _python_files(EXTERNAL_ROOT)

    for path in component_files:
        findings["component_assurance_imports_internal_evaluation"].extend(
            _import_hits(path, ("scripts.evaluation.internal",))
        )
        findings["component_assurance_imports_external_deepeval"].extend(
            _import_hits(
                path,
                ("scripts.evaluation.external", "deepeval"),
            )
        )
        findings["mutable_artifact_cross_write"].extend(
            _cross_write_hits(path, "component_assurance")
        )

    for path in internal_files:
        findings["internal_evaluation_imports_external_deepeval"].extend(
            _import_hits(path, ("scripts.evaluation.external",))
        )
        findings["internal_evaluation_imports_deepeval_library"].extend(
            _import_hits(path, ("deepeval", "DeepEvalBaseLLM"))
        )
        findings["internal_evaluation_reads_deepeval_credentials"].extend(
            _text_hits(path, (DEEPEVAL_CRED_RE, DEEPEVAL_CRED_SUB_RE))
        )
        findings["mutable_artifact_cross_write"].extend(
            _cross_write_hits(path, "internal_system_evaluation")
        )

    for path in external_files:
        findings["external_deepeval_imports_scenario_runner"].extend(
            _import_hits(path, EXTERNAL_FORBIDDEN_SCENARIO_PREFIXES)
        )
        findings["external_deepeval_imports_runtime_stage"].extend(
            _import_hits(path, EXTERNAL_FORBIDDEN_RUNTIME_PREFIXES)
        )
        findings["external_deepeval_reads_agent_credentials"].extend(
            _text_hits(path, (LLM_CRED_RE, LLM_CRED_SUB_RE))
        )
        findings["external_deepeval_pipeline_execution"].extend(
            _pipeline_call_hits(path)
        )
        findings["mutable_artifact_cross_write"].extend(
            _cross_write_hits(path, "external_deepeval")
        )

    internal_modules = _module_imports_from_files(internal_files)
    external_modules = _module_imports_from_files(external_files)
    shared = sorted(internal_modules & external_modules)
    allowed_shared_prefixes = (
        "fire_agent_demo.shared.evaluation_contracts",
        "fire_agent_demo.shared.paths",
    )
    for module in shared:
        if any(
            module == prefix or module.startswith(f"{prefix}.")
            for prefix in allowed_shared_prefixes
        ):
            continue
        # Shared transitional live_models helpers are not plane-owned runners.
        # Count only modules that look like dual-owned runners/metrics.
        base = module.rsplit(".", 1)[-1]
        if base.startswith("run_") or base.endswith("_runner") or "runner" in base:
            findings["shared_runner"].append(module)
        if "metric" in base:
            findings["shared_metric_implementation"].append(module)

    workflows = REPO_ROOT / ".github" / "workflows"
    if workflows.is_dir():
        for path in sorted(workflows.glob("*.yml")) + sorted(workflows.glob("*.yaml")):
            text = path.read_text(encoding="utf-8")
            has_internal = "run_internal_system_evaluation.py" in text
            has_external = "run_external_deepeval.py" in text or (
                "run_frozen_deepeval.py" in text
                and "run_agent_brain_matrix.py" in text
            )
            # Legacy unified entry that still mixes both planes.
            has_unified_mix = (
                "run_live_model_evaluation.py" in text
                and ("run-deepeval" in text or "probe-judge" in text)
                and ("probe-agent" in text or "generate-predictions" in text)
            )
            if (has_internal and has_external) or has_unified_mix:
                findings["shared_workflow_job"].append(_relative(path))

    # Ownership: each plane-owned path must have exactly one owner.
    owned_paths = []
    for plane in config.get("planes") or []:
        for prefix in plane.get("prefixes") or []:
            target = REPO_ROOT / prefix
            owned_paths.extend(_python_files(target))
    for path in owned_paths:
        relative = _relative(path)
        owners = _owner_for_relative(relative, config)
        # Filter to plane owners only for conflict detection.
        plane_owners = [
            owner
            for owner in owners
            if owner
            in {"component_assurance", "internal_system_evaluation", "external_deepeval"}
        ]
        if len(plane_owners) > 1:
            findings["ownership_conflicts"].append(
                f"{relative}: {sorted(set(plane_owners))}"
            )

    metrics = {
        "component_assurance_imports_internal_evaluation_count": len(
            findings["component_assurance_imports_internal_evaluation"]
        ),
        "component_assurance_imports_external_deepeval_count": len(
            findings["component_assurance_imports_external_deepeval"]
        ),
        "internal_evaluation_imports_external_deepeval_count": len(
            findings["internal_evaluation_imports_external_deepeval"]
        ),
        "internal_evaluation_imports_deepeval_library_count": len(
            findings["internal_evaluation_imports_deepeval_library"]
        ),
        "internal_evaluation_reads_deepeval_credentials_count": len(
            findings["internal_evaluation_reads_deepeval_credentials"]
        ),
        "external_deepeval_imports_scenario_runner_count": len(
            findings["external_deepeval_imports_scenario_runner"]
        ),
        "external_deepeval_imports_runtime_stage_count": len(
            findings["external_deepeval_imports_runtime_stage"]
        ),
        "external_deepeval_reads_agent_credentials_count": len(
            findings["external_deepeval_reads_agent_credentials"]
        ),
        "external_deepeval_pipeline_execution_count": len(
            findings["external_deepeval_pipeline_execution"]
        ),
        "mutable_artifact_cross_write_count": len(findings["mutable_artifact_cross_write"]),
        "shared_runner_count": len(findings["shared_runner"]),
        "shared_metric_implementation_count": len(
            findings["shared_metric_implementation"]
        ),
        "shared_workflow_job_count": len(findings["shared_workflow_job"]),
        "ownership_conflict_count": len(findings["ownership_conflicts"]),
    }
    ok = all(value == 0 for key, value in metrics.items() if key.endswith("_count"))
    return {
        "schema_version": "evaluation-architecture-report-v1",
        "ok": ok,
        "metrics": metrics,
        "findings": findings,
        "shared_allowed": ["src/fire_agent_demo/shared/evaluation_contracts/"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json",
        action="store_true",
        help="print full JSON report (default)",
    )
    parser.parse_args(argv)
    report = build_report()
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
