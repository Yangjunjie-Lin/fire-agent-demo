"""Generate the pre-migration Canonical Architecture Consolidation inventory.

The inventory is intentionally read-only with respect to tracked repository
content.  It records the exact baseline used to plan the physical migration.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = REPO_ROOT / "outputs" / "architecture_consolidation" / "baseline"


def _git_files(pattern: str | None = None) -> list[str]:
    command = ["git", "-c", "core.quotepath=false", "ls-files"]
    if pattern:
        command.append(pattern)
    completed = subprocess.run(
        command,
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return sorted(line for line in completed.stdout.splitlines() if line)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _file_records(paths: Iterable[str]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for relative in sorted(paths):
        path = REPO_ROOT / relative
        records.append(
            {
                "path": relative.replace("\\", "/"),
                "bytes": path.stat().st_size,
                "sha256": _sha256(path),
            }
        )
    return records


def _module_name(relative: str) -> str | None:
    path = Path(relative)
    if path.suffix != ".py" or path.parts[:2] != ("src", "fire_agent_demo"):
        return None
    parts = list(path.with_suffix("").parts[1:])
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _imports(path: Path) -> tuple[list[str], list[str]]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        return [], []
    imports: set[str] = set()
    dynamic: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.add(node.module)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "import_module"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            dynamic.add(node.args[0].value)
    return sorted(imports), sorted(dynamic)


def _import_graph(source_files: list[str]) -> dict[str, Any]:
    nodes: list[dict[str, Any]] = []
    internal_edges: list[dict[str, str]] = []
    external_edges: list[dict[str, str]] = []
    module_by_path = {
        relative: module
        for relative in source_files
        if (module := _module_name(relative)) is not None
    }
    known_modules = set(module_by_path.values())
    for relative, module in sorted(module_by_path.items()):
        imports, dynamic = _imports(REPO_ROOT / relative)
        nodes.append(
            {
                "module": module,
                "path": relative.replace("\\", "/"),
                "imports": imports,
                "dynamic_imports": dynamic,
            }
        )
        for imported in imports + dynamic:
            target = next(
                (
                    candidate
                    for candidate in known_modules
                    if imported == candidate or imported.startswith(candidate + ".")
                ),
                None,
            )
            edge = {"from": module, "to": target or imported}
            if imported.startswith("fire_agent_demo."):
                internal_edges.append(edge)
            else:
                external_edges.append(edge)
    return {
        "schema_version": "architecture-convergence-m4-import-graph-v1",
        "nodes": nodes,
        "internal_edges": internal_edges,
        "external_edges": external_edges,
    }


def _public_imports(source_files: list[str]) -> dict[str, Any]:
    packages: list[dict[str, Any]] = []
    for relative in source_files:
        path = Path(relative)
        if path.name != "__init__.py":
            continue
        source = (REPO_ROOT / relative).read_text(encoding="utf-8")
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        exports: list[str] = []
        reexports: list[dict[str, Any]] = []
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "__all__":
                        try:
                            value = ast.literal_eval(node.value)
                        except (ValueError, TypeError):
                            value = []
                        if isinstance(value, (list, tuple)):
                            exports.extend(str(item) for item in value)
            elif isinstance(node, ast.ImportFrom):
                reexports.append(
                    {
                        "module": node.module,
                        "names": [alias.asname or alias.name for alias in node.names],
                    }
                )
        packages.append(
            {
                "path": relative.replace("\\", "/"),
                "module": _module_name(relative),
                "all": sorted(set(exports)),
                "reexports": reexports,
            }
        )
    return {
        "schema_version": "architecture-convergence-m4-public-imports-v1",
        "packages": packages,
    }


def _entrypoints(files: list[str]) -> dict[str, Any]:
    script_entries = [
        path.replace("\\", "/")
        for path in files
        if path.startswith("scripts/") and path.endswith(".py")
    ]
    module_entries = [
        path.replace("\\", "/")
        for path in files
        if path.endswith("/__main__.py")
    ]
    return {
        "schema_version": "architecture-convergence-m4-entrypoints-v1",
        "scripts": sorted(script_entries),
        "module_entrypoints": sorted(module_entries),
        "canonical_cli": [
            "scripts/run_scenario.py",
            "scripts/evaluation/fireagent_bench/run_fireagent_bench.py",
            "scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py",
            "scripts/resource_admin/build_resource_index.py",
        ],
    }


def _ownership(relative: str) -> tuple[str, str, str, str]:
    normalized = relative.replace("\\", "/")
    prefix_map = (
        ("src/fire_agent_demo/input/", "runtime", "input", "input canonicalization", "runtime/stages/input"),
        ("src/fire_agent_demo/safe_router/", "runtime", "routing", "routing", "runtime/stages/routing"),
        ("src/fire_agent_demo/assessment/", "runtime", "risk", "risk assessment", "runtime/stages/risk"),
        ("src/fire_agent_demo/agent/escp/", "runtime", "escp", "planning and verification", "runtime/stages/decision/escp"),
        ("src/fire_agent_demo/agent/safety/", "runtime", "safety_checker", "assistive action safety", "runtime/stages/safety/checker"),
        ("src/fire_agent_demo/composition/", "runtime", "output", "presentation and release", "runtime/stages/output"),
        ("src/fire_agent_demo/pipeline/", "runtime", "pipeline", "runtime control", "runtime/pipeline"),
        ("src/fire_agent_demo/evaluation/", "control_plane", "evaluation", "external evaluation", "control_planes/evaluation"),
        ("src/fire_agent_demo/resource_admin/", "control_plane", "resource_admin", "offline resource management", "control_planes/resource_admin"),
        ("src/fire_agent_demo/foundation/", "control_plane", "resource_refresh", "offline resource refresh", "control_planes/resource_refresh"),
        ("src/fire_agent_demo/scenario_runner/", "control_plane", "scenario_runner", "runtime invocation", "control_planes/scenario_runner"),
        ("src/fire_agent_demo/llm/", "shared", "llm", "LLM transport", "shared/llm"),
        ("src/fire_agent_demo/config/", "shared", "config", "configuration", "shared/config"),
        ("src/fire_agent_demo/resources/", "shared", "resources", "resource loading", "shared/resources"),
        ("src/fire_agent_demo/security/", "shared", "security", "security infrastructure", "shared/security"),
    )
    for prefix, domain, stage, authority, target in prefix_map:
        if normalized.startswith(prefix):
            return domain, stage, authority, target
    if normalized.startswith("src/fire_agent_demo/agent/"):
        return "runtime", "agent_brain_or_fusion", "candidate selection or fusion", "runtime/stages/decision/agent_brain"
    if normalized.startswith(("src/fire_agent_demo/knowledge/", "src/fire_agent_demo/retrieval/")):
        return "runtime", "context_evidence", "evidence retrieval", "runtime/stages/context/evidence"
    if normalized.startswith("src/fire_agent_demo/rules/"):
        return "runtime", "context_rules", "rule evaluation", "runtime/stages/context/rules"
    if normalized.startswith(("src/fire_agent_demo/dynamic_state/", "src/fire_agent_demo/events/")):
        return "runtime", "context_state", "dynamic state", "runtime/stages/context/state"
    return "unclassified", "unclassified", "none", ""


def _ownership_candidates(source_files: list[str]) -> dict[str, Any]:
    candidates = []
    for relative in source_files:
        domain, stage, authority, target = _ownership(relative)
        candidates.append(
            {
                "path": relative.replace("\\", "/"),
                "domain": domain,
                "stage": stage,
                "authority": authority,
                "target_package": target,
            }
        )
    return {
        "schema_version": "architecture-convergence-m4-stage-ownership-v1",
        "candidates": candidates,
    }


def _duplicates(files: list[str]) -> dict[str, Any]:
    by_hash: dict[str, list[str]] = defaultdict(list)
    by_name: dict[str, list[str]] = defaultdict(list)
    facades: list[dict[str, Any]] = []
    for relative in files:
        path = REPO_ROOT / relative
        if path.suffix != ".py":
            continue
        by_hash[_sha256(path)].append(relative.replace("\\", "/"))
        by_name[path.name].append(relative.replace("\\", "/"))
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        meaningful = [
            node
            for node in tree.body
            if not (
                isinstance(node, ast.Expr)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            )
        ]
        if meaningful and all(
            isinstance(node, (ast.Import, ast.ImportFrom, ast.Assign)) for node in meaningful
        ):
            facades.append(
                {
                    "path": relative.replace("\\", "/"),
                    "top_level_nodes": len(meaningful),
                }
            )
    return {
        "schema_version": "architecture-convergence-m4-duplicate-candidates-v1",
        "exact_content_groups": [
            {"sha256": digest, "paths": sorted(paths)}
            for digest, paths in sorted(by_hash.items())
            if len(paths) > 1
        ],
        "same_basename_groups": [
            {"basename": name, "paths": sorted(paths)}
            for name, paths in sorted(by_name.items())
            if len(paths) > 1
        ],
        "thin_facade_candidates": sorted(facades, key=lambda item: item["path"]),
    }


def _migration_entry(relative: str) -> dict[str, Any]:
    normalized = relative.replace("\\", "/")
    domain, stage, authority, target_package = _ownership(normalized)
    target = normalized
    action = "keep"
    reason = "already outside the production package migration scope"
    if normalized.startswith("src/fire_agent_demo/") and target_package:
        suffix = normalized.rsplit("/", 1)[-1]
        target = f"src/fire_agent_demo/{target_package}/{suffix}"
        action = "move"
        reason = "align physical ownership with the canonical authority chain"
    if normalized in {
        "src/fire_agent_demo/agent/safety_checker.py",
        "src/fire_agent_demo/architecture_boundary.py",
        "src/fire_agent_demo/llm_boundary.py",
    }:
        action = "compatibility_shim"
        reason = "tracked public import requires a one-release-cycle deprecation shim"
    return {
        "old_path": normalized,
        "target_path": target,
        "domain": domain,
        "stage": stage,
        "authority": authority,
        "action": action,
        "reason": reason,
        "public_api": normalized.endswith("/__init__.py"),
        "imports_to_update": [],
        "tests_to_update": [],
        "docs_to_update": [],
    }


def _run_help(command: list[str]) -> dict[str, Any]:
    completed = subprocess.run(
        command,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    return {
        "command": command,
        "exit_code": completed.returncode,
        "stdout_sha256": hashlib.sha256(completed.stdout.encode("utf-8")).hexdigest(),
        "stderr_sha256": hashlib.sha256(completed.stderr.encode("utf-8")).hexdigest(),
        "stdout": completed.stdout,
        "stderr": completed.stderr,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--baseline-sha", required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    all_files = _git_files()
    source_files = [
        path for path in all_files if path.startswith("src/fire_agent_demo/") and path.endswith(".py")
    ]
    categories = {
        "source_file_inventory.json": source_files,
        "test_file_inventory.json": [path for path in all_files if path.startswith("tests/")],
        "documentation_inventory.json": [
            path for path in all_files if path.startswith("docs/") or path.startswith("README")
        ],
        "schema_inventory.json": [path for path in all_files if path.startswith("schemas/")],
        "config_inventory.json": [path for path in all_files if path.startswith("configs/")],
        "script_inventory.json": [path for path in all_files if path.startswith("scripts/")],
    }
    for filename, paths in categories.items():
        _write_json(
            output / filename,
            {
                "schema_version": "architecture-convergence-m4-file-inventory-v1",
                "baseline_sha": args.baseline_sha,
                "count": len(paths),
                "files": _file_records(paths),
            },
        )

    import_graph = _import_graph(source_files)
    import_graph["baseline_sha"] = args.baseline_sha
    _write_json(output / "import_graph.json", import_graph)
    _write_json(output / "public_imports.json", _public_imports(source_files))
    _write_json(output / "entrypoint_inventory.json", _entrypoints(all_files))
    _write_json(output / "stage_ownership_candidates.json", _ownership_candidates(source_files))
    _write_json(output / "duplicate_candidate_report.json", _duplicates(all_files))

    cli_commands = [
        [sys.executable, "scripts/run_scenario.py", "--help"],
        [sys.executable, "scripts/evaluation/fireagent_bench/run_fireagent_bench.py", "--help"],
        [
            sys.executable,
            "scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py",
            "--help",
        ],
        [sys.executable, "scripts/resource_admin/build_resource_index.py", "--help"],
    ]
    _write_json(
        output / "baseline_cli_inventory.json",
        {
            "schema_version": "architecture-convergence-m4-cli-inventory-v1",
            "baseline_sha": args.baseline_sha,
            "commands": [_run_help(command) for command in cli_commands],
        },
    )

    fingerprints = {
        "schema_version": "architecture-convergence-m4-behavior-fingerprints-v1",
        "baseline_sha": args.baseline_sha,
        "stage_registry_sha256": _sha256(
            REPO_ROOT / "src/fire_agent_demo/pipeline/stage_registry.py"
        ),
        "stage_contracts_sha256": _sha256(
            REPO_ROOT / "src/fire_agent_demo/pipeline/stage_contracts.py"
        ),
        "runtime_config_sha256": _sha256(REPO_ROOT / "configs/runtime/default_v1.yaml"),
        "tracked_tree_sha256": hashlib.sha256(
            "\n".join(f"{path}:{_sha256(REPO_ROOT / path)}" for path in all_files).encode("utf-8")
        ).hexdigest(),
    }
    _write_json(output / "baseline_behavior_fingerprints.json", fingerprints)
    _write_json(
        output / "baseline_metrics.json",
        {
            "schema_version": "architecture-convergence-m4-baseline-metrics-v1",
            "baseline_sha": args.baseline_sha,
            "metrics_source": "generated by unchanged Deterministic Safety Assurance/Proof-Carrying Output Assurance benchmark runners",
            "real_world_execution_allowed": False,
            "paid_api_calls": 0,
        },
    )

    migration_paths = [
        path
        for path in all_files
        if path.startswith(("src/", "tests/", "docs/", "schemas/", "configs/", "scripts/"))
    ]
    _write_json(
        output.parent / "migration_plan.json",
        {
            "schema_version": "architecture-convergence-m4-migration-plan-v1",
            "baseline_sha": args.baseline_sha,
            "entries": [_migration_entry(path) for path in migration_paths],
        },
    )
    print(json.dumps({"output": str(output), "files": len(all_files)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
