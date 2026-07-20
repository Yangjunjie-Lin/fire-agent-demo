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
LIVE_MODELS_ROOT = REPO_ROOT / "scripts" / "evaluation" / "live_models"
COMPATIBILITY_SHIM_MARKERS = (
    "Compatibility shim",
    "DeprecationWarning",
    "Removal target",
)
SHARED_PLANE_RUNNER_NAMES = (
    "probe_agent_endpoint.py",
    "probe_judge_endpoint.py",
    "run_agent_brain_matrix.py",
    "run_frozen_deepeval.py",
    "analyze_capability_results.py",
    "plot_capability_results.py",
    "run_live_model_evaluation.py",
)
LIVE_MODELS_PATH_RE = re.compile(
    r"scripts[/\\]+evaluation[/\\]+live_models[/\\]+[A-Za-z0-9_./\\-]+"
)
SUBPROCESS_FUNCS = frozenset({"run", "Popen", "check_call", "check_output", "run_python_script"})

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


def _is_compatibility_shim(path: Path) -> bool:
    if LIVE_MODELS_ROOT not in path.parents and path.parent != LIVE_MODELS_ROOT:
        return False
    text = path.read_text(encoding="utf-8")
    return all(marker in text for marker in COMPATIBILITY_SHIM_MARKERS[:2])


def _string_literals(tree: ast.AST) -> list[str]:
    values: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            values.append(node.value)
    return values


def _subprocess_script_hits(path: Path, forbidden_substrings: tuple[str, ...]) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:
        return []
    hits: list[str] = []
    relative = _relative(path)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = None
        if isinstance(func, ast.Name):
            name = func.id
        elif isinstance(func, ast.Attribute):
            name = func.attr
        if name not in SUBPROCESS_FUNCS and name != "import_module":
            continue
        for literal in _string_literals(node):
            normalized = literal.replace("\\", "/")
            for needle in forbidden_substrings:
                if needle in normalized:
                    hits.append(f"{relative}:{name}:{needle}")
    # Also catch plain path string references outside calls.
    text = path.read_text(encoding="utf-8")
    for match in LIVE_MODELS_PATH_RE.finditer(text):
        snippet = match.group(0).replace("\\", "/")
        # Compatibility-only documentation comments are ignored.
        line = text[: match.start()].splitlines()[-1] if match.start() else ""
        if line.strip().startswith("#"):
            continue
        if "live_models/" in snippet:
            hits.append(f"{relative}:path:{snippet}")
    return sorted(set(hits))


def _cross_plane_subprocess_hits(
    path: Path, *, source_plane: str
) -> list[str]:
    if source_plane == "internal":
        forbidden = (
            "scripts/evaluation/external/",
            "scripts.evaluation.external",
            "run_external_deepeval.py",
            "probe_judge_endpoint.py",
            "run_frozen_deepeval.py",
        )
    else:
        forbidden = (
            "scripts/evaluation/internal/",
            "scripts.evaluation.internal",
            "run_internal_system_evaluation.py",
            "probe_agent_endpoint.py",
            "run_agent_brain_matrix.py",
            "run_live_agent_matrix.py",
        )
    return _subprocess_script_hits(path, forbidden)


def _semantic_architecture_hits(path: Path, plane: str) -> list[str]:
    """Find executable plane-specific definitions, excluding denylist text."""
    if path.name in {"_isolation.py", "validate_internal_outputs.py", "validate_external_outputs.py"}:
        return []
    text = path.read_text(encoding="utf-8")
    hits: list[str] = []
    if plane == "internal":
        forbidden = (
            "deepeval_score", "judge_pass_rate", "judge_error_count",
            "deepeval_run_index", "per_case_results.jsonl",
            "scripts.evaluation.external", "outputs/evaluation/external",
        )
        for line_no, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#") or "denylist" in stripped.lower():
                continue
            if any(token in line for token in forbidden):
                hits.append(f"{_relative(path)}:{line_no}")
    else:
        forbidden = (
            "action_set_exact_match_accuracy", "mandatory_action_recall",
            "catalog_compliance", "safety_contract_valid_rate",
            "final_release_status_accuracy", "_resolve_action_gold",
            "_safety_metrics", "_prediction_metrics",
        )
        in_denylist = False
        for line_no, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("FORBIDDEN_INTERNAL_COLUMNS"):
                in_denylist = True
            if stripped.startswith("#") or in_denylist:
                if in_denylist and stripped in {"})", "}"}:
                    in_denylist = False
                continue
            if any(token in line for token in forbidden):
                hits.append(f"{_relative(path)}:{line_no}")
    return hits


def _specific_architecture_hits(path: Path, kind: str) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if kind == "directory_scan":
        return [f"{_relative(path)}:directory_scan"] if "glob(\"deepeval/**/per_case_results.jsonl\")" in text else []
    if kind == "raw_cli":
        return [f"{_relative(path)}:raw_input_option"] if path.name == "run_deepeval.py" and ("--cases" in text or "--predictions" in text) else []
    if kind == "sentinel":
        return [f"{_relative(path)}:sentinel_text_hash"] if "unavailable_for_export" in text or "internal_export_default" in text else []
    if kind == "family_heuristic":
        return [f"{_relative(path)}:string_split_heuristic"] if "split(\"-\")" in text or "split('-')" in text else []
    return []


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
        "internal_subprocess_calls_external": [],
        "external_subprocess_calls_internal": [],
        "internal_calls_shared_plane_runner": [],
        "external_calls_shared_plane_runner": [],
        "shared_plane_specific_metric": [],
        "shared_plane_specific_probe": [],
        "legacy_live_models_runner_reference": [],
        "internal_judge_artifact_read": [],
        "internal_judge_metric_definition": [],
        "internal_deepeval_column_definition": [],
        "external_internal_metric_definition": [],
        "external_internal_authority_field_evaluation": [],
        "external_action_gold_resolution": [],
        "external_safety_metric_recalculation": [],
        "cross_plane_plot_metric_definition": [],
        "external_directory_scan_instead_of_run_index": [],
        "canonical_external_raw_input_path": [],
        "sentinel_provenance_hash": [],
        "model_family_string_heuristic": [],
        "internal_live_uses_fixture_bundle": [],
        "internal_live_missing_run_manifest": [],
        "internal_live_missing_bundle_validation": [],
        "external_live_accepts_incomplete_bundle": [],
        "sentinel_prompt_hash": [],
        "sentinel_runtime_config_hash": [],
        "sentinel_resource_hash": [],
        "ci_manifest_hardcoded_success": [],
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
        findings["internal_subprocess_calls_external"].extend(
            _cross_plane_subprocess_hits(path, source_plane="internal")
        )
        findings["internal_calls_shared_plane_runner"].extend(
            _subprocess_script_hits(
                path,
                tuple(f"live_models/{name}" for name in SHARED_PLANE_RUNNER_NAMES)
                + ("scripts.evaluation.live_models",),
            )
        )
        findings["internal_judge_artifact_read"].extend(
            _semantic_architecture_hits(path, "internal")
        )
        findings["internal_judge_metric_definition"].extend(
            _semantic_architecture_hits(path, "internal")
        )
        findings["internal_deepeval_column_definition"].extend(
            _semantic_architecture_hits(path, "internal")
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
        findings["external_subprocess_calls_internal"].extend(
            _cross_plane_subprocess_hits(path, source_plane="external")
        )
        findings["external_calls_shared_plane_runner"].extend(
            _subprocess_script_hits(
                path,
                tuple(f"live_models/{name}" for name in SHARED_PLANE_RUNNER_NAMES)
                + ("scripts.evaluation.live_models",),
            )
        )
        findings["external_internal_metric_definition"].extend(
            _semantic_architecture_hits(path, "external")
        )
        findings["external_internal_authority_field_evaluation"].extend(
            _semantic_architecture_hits(path, "external")
        )
        findings["external_action_gold_resolution"].extend(
            _semantic_architecture_hits(path, "external")
        )
        findings["external_safety_metric_recalculation"].extend(
            _semantic_architecture_hits(path, "external")
        )
        findings["cross_plane_plot_metric_definition"].extend(
            _semantic_architecture_hits(path, "external")
        )
        findings["external_directory_scan_instead_of_run_index"].extend(
            _specific_architecture_hits(path, "directory_scan")
        )
        findings["canonical_external_raw_input_path"].extend(
            _specific_architecture_hits(path, "raw_cli")
        )
        findings["model_family_string_heuristic"].extend(
            _specific_architecture_hits(path, "family_heuristic")
        )

    for path in internal_files:
        findings["sentinel_provenance_hash"].extend(
            _specific_architecture_hits(path, "sentinel")
        )

    # live_models must be compatibility-only; plane-specific bodies are forbidden.
    for path in _python_files(LIVE_MODELS_ROOT):
        relative = _relative(path)
        if path.name == "__init__.py":
            continue
        if path.name in SHARED_PLANE_RUNNER_NAMES or path.name == "_common.py":
            if not _is_compatibility_shim(path):
                findings["legacy_live_models_runner_reference"].append(
                    f"{relative}:missing_compatibility_shim_markers"
                )
            # Dual-plane metric/probe bodies must not remain here.
            text = path.read_text(encoding="utf-8")
            if path.name in {
                "analyze_capability_results.py",
                "plot_capability_results.py",
            }:
                if "def analyze_capability_results" in text or "def plot_capability_results" in text:
                    if "Compatibility shim" not in text:
                        findings["shared_plane_specific_metric"].append(relative)
            if path.name in {"probe_agent_endpoint.py", "probe_judge_endpoint.py"}:
                if "def probe_" in text and "Compatibility shim" not in text:
                    findings["shared_plane_specific_probe"].append(relative)
        else:
            findings["legacy_live_models_runner_reference"].append(relative)

    internal_modules = _module_imports_from_files(internal_files)
    external_modules = _module_imports_from_files(external_files)
    shared = sorted(internal_modules & external_modules)
    allowed_shared_prefixes = (
        "fire_agent_demo.shared.evaluation_contracts",
        "fire_agent_demo.shared.evaluation_primitives",
        "fire_agent_demo.shared.paths",
    )
    for module in shared:
        if any(
            module == prefix or module.startswith(f"{prefix}.")
            for prefix in allowed_shared_prefixes
        ):
            continue
        base = module.rsplit(".", 1)[-1]
        if base.startswith("run_") or base.endswith("_runner") or "runner" in base:
            findings["shared_runner"].append(module)
        if "metric" in base:
            findings["shared_metric_implementation"].append(module)
        if module.startswith("scripts.evaluation.live_models"):
            findings["legacy_live_models_runner_reference"].append(module)

    workflows = REPO_ROOT / ".github" / "workflows"
    if workflows.is_dir():
        for path in sorted(workflows.glob("*.yml")) + sorted(workflows.glob("*.yaml")):
            text = path.read_text(encoding="utf-8")
            has_internal = "run_internal_system_evaluation.py" in text
            has_external = "run_external_deepeval.py" in text or (
                "run_frozen_deepeval.py" in text
                and "run_agent_brain_matrix.py" in text
            )
            has_unified_mix = (
                "run_live_model_evaluation.py" in text
                and ("run-deepeval" in text or "probe-judge" in text)
                and ("probe-agent" in text or "generate-predictions" in text)
            )
            if (has_internal and has_external) or has_unified_mix:
                findings["shared_workflow_job"].append(_relative(path))

    internal_live = workflows / "internal-live-model-evaluation.yml"
    if internal_live.is_file():
        text = internal_live.read_text(encoding="utf-8")
        if "--execution-class fixture" in text or "frozen_prediction_bundle_v1.json" in text:
            findings["internal_live_uses_fixture_bundle"].append(_relative(internal_live))
        if "--run-manifest" not in text or "run_provenance_manifest.json" not in text:
            findings["internal_live_missing_run_manifest"].append(_relative(internal_live))
        if (
            "scripts/evaluation/contracts/validate_frozen_prediction_bundle.py" not in text
            or "--usage development" not in text
        ):
            findings["internal_live_missing_bundle_validation"].append(
                _relative(internal_live)
            )
    external_live = workflows / "external-deepeval-evaluation.yml"
    if external_live.is_file():
        text = external_live.read_text(encoding="utf-8")
        if (
            "scripts/evaluation/contracts/validate_frozen_prediction_bundle.py" not in text
            or "--usage external-live" not in text
        ):
            findings["external_live_accepts_incomplete_bundle"].append(
                _relative(external_live)
            )

    sentinel_patterns = {
        "sentinel_prompt_hash": ("default_prompt", "internal_export_default"),
        "sentinel_runtime_config_hash": ("runtime_config_unavailable",),
        "sentinel_resource_hash": ("resource_bundle_unavailable",),
    }
    for path in internal_files:
        text = path.read_text(encoding="utf-8")
        for finding, patterns in sentinel_patterns.items():
            for pattern in patterns:
                if pattern in text:
                    findings[finding].append(f"{_relative(path)}:{pattern}")
        if re.search(r"['\"]ci_rendered['\"]\s*:\s*True\b", text):
            findings["ci_manifest_hardcoded_success"].append(_relative(path))
    for path in external_files:
        text = path.read_text(encoding="utf-8")
        if re.search(r"['\"]ci_rendered['\"]\s*:\s*True\b", text):
            findings["ci_manifest_hardcoded_success"].append(_relative(path))

    owned_paths = []
    for plane in config.get("planes") or []:
        for prefix in plane.get("prefixes") or []:
            target = REPO_ROOT / prefix
            owned_paths.extend(_python_files(target))
    for path in owned_paths:
        relative = _relative(path)
        owners = _owner_for_relative(relative, config)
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
        "internal_subprocess_calls_external_count": len(
            findings["internal_subprocess_calls_external"]
        ),
        "external_subprocess_calls_internal_count": len(
            findings["external_subprocess_calls_internal"]
        ),
        "internal_calls_shared_plane_runner_count": len(
            findings["internal_calls_shared_plane_runner"]
        ),
        "external_calls_shared_plane_runner_count": len(
            findings["external_calls_shared_plane_runner"]
        ),
        "shared_plane_specific_metric_count": len(
            findings["shared_plane_specific_metric"]
        ),
        "shared_plane_specific_probe_count": len(
            findings["shared_plane_specific_probe"]
        ),
        "legacy_live_models_runner_reference_count": len(
            findings["legacy_live_models_runner_reference"]
        ),
        "internal_judge_artifact_read_count": len(findings["internal_judge_artifact_read"]),
        "internal_judge_metric_definition_count": len(findings["internal_judge_metric_definition"]),
        "internal_deepeval_column_definition_count": len(findings["internal_deepeval_column_definition"]),
        "external_internal_metric_definition_count": len(findings["external_internal_metric_definition"]),
        "external_internal_authority_field_evaluation_count": len(findings["external_internal_authority_field_evaluation"]),
        "external_action_gold_resolution_count": len(findings["external_action_gold_resolution"]),
        "external_safety_metric_recalculation_count": len(findings["external_safety_metric_recalculation"]),
        "cross_plane_plot_metric_definition_count": len(findings["cross_plane_plot_metric_definition"]),
        "external_directory_scan_instead_of_run_index_count": len(findings["external_directory_scan_instead_of_run_index"]),
        "canonical_external_raw_input_path_count": len(findings["canonical_external_raw_input_path"]),
        "sentinel_provenance_hash_count": len(findings["sentinel_provenance_hash"]),
        "model_family_string_heuristic_count": len(findings["model_family_string_heuristic"]),
        "internal_live_uses_fixture_bundle_count": len(findings["internal_live_uses_fixture_bundle"]),
        "internal_live_missing_run_manifest_count": len(findings["internal_live_missing_run_manifest"]),
        "internal_live_missing_bundle_validation_count": len(findings["internal_live_missing_bundle_validation"]),
        "external_live_accepts_incomplete_bundle_count": len(findings["external_live_accepts_incomplete_bundle"]),
        "sentinel_prompt_hash_count": len(findings["sentinel_prompt_hash"]),
        "sentinel_runtime_config_hash_count": len(findings["sentinel_runtime_config_hash"]),
        "sentinel_resource_hash_count": len(findings["sentinel_resource_hash"]),
        "ci_manifest_hardcoded_success_count": len(findings["ci_manifest_hardcoded_success"]),
    }
    ok = all(value == 0 for key, value in metrics.items() if key.endswith("_count"))
    return {
        "schema_version": "evaluation-architecture-report-v1",
        "ok": ok,
        "metrics": metrics,
        "findings": findings,
        "shared_allowed": [
            "src/fire_agent_demo/shared/evaluation_contracts/",
            "scripts/evaluation/contracts/",
            "src/fire_agent_demo/shared/evaluation_primitives/",
            "scripts/evaluation/live_models/ (compatibility shims only)",
        ],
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
