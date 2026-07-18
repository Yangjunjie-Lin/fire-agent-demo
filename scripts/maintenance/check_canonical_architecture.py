"""Validate the frozen Canonical Architecture Consolidation package contract."""

from __future__ import annotations

import argparse
import ast
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "architecture" / "package_ownership_v1.yaml"
DEFAULT_OUTPUT = (
    REPO_ROOT
    / "outputs"
    / "architecture_consolidation"
    / "architecture_report.json"
)
LEGACY_PREFIXES = (
    "fire_agent_demo.agent",
    "fire_agent_demo.assessment",
    "fire_agent_demo.composition",
    "fire_agent_demo.safe_router",
    "fire_agent_demo.pipeline",
    "fire_agent_demo.input",
    "fire_agent_demo.knowledge",
    "fire_agent_demo.retrieval",
    "fire_agent_demo.rules",
    "fire_agent_demo.dynamic_state",
    "fire_agent_demo.events",
    "fire_agent_demo.llm",
    "fire_agent_demo.config",
    "fire_agent_demo.resources",
    "fire_agent_demo.security",
    "fire_agent_demo.evaluation",
    "fire_agent_demo.scenario_runner",
    "fire_agent_demo.resource_admin",
    "fire_agent_demo.foundation",
)
PROVIDER_PREFIXES = ("openai", "anthropic", "google.generativeai")
CONTRACT_CONSTANTS = {
    "CANONICAL_PIPELINE_ORDER_V1",
    "MODEL_BACKED_ONLINE_STAGES",
    "CANONICAL_STAGE_REGISTRY_V1",
}
CANONICAL_PREFIXES = (
    "src/fire_agent_demo/runtime/",
    "src/fire_agent_demo/shared/",
    "src/fire_agent_demo/control_planes/",
)
LAYER_RANK = {
    "shared": 0,
    "runtime_contracts": 1,
    "runtime_stages": 2,
    "runtime_pipeline": 3,
    "control_planes": 4,
    "compatibility": 5,
}


@dataclass(frozen=True)
class Ownership:
    owner: str
    layer: str
    stage: str
    authority: str


def _source_files() -> list[Path]:
    return sorted((REPO_ROOT / "src" / "fire_agent_demo").rglob("*.py"))


def _relative(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def _module_name(path: Path) -> str:
    relative = path.relative_to(REPO_ROOT / "src").with_suffix("")
    parts = list(relative.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _ownership_matches(relative: str, config: dict[str, Any]) -> list[Ownership]:
    matches: list[Ownership] = []
    for rule in config["packages"]:
        exact = set(rule.get("exact_paths") or [])
        prefixes = tuple(rule.get("prefixes") or [])
        if relative in exact or relative.startswith(prefixes):
            matches.append(
                Ownership(
                    owner=str(rule["owner"]),
                    layer=str(rule["layer"]),
                    stage=str(rule["stage"]),
                    authority=str(rule["authority"]),
                )
            )
    return matches


def _import_names(tree: ast.AST, current_module: str) -> list[tuple[str, int]]:
    imports: list[tuple[str, int]] = []
    package = current_module.rpartition(".")[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend((alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = str(node.module or "")
            if node.level:
                base_parts = package.split(".") if package else []
                keep = max(len(base_parts) - node.level + 1, 0)
                prefix = ".".join(base_parts[:keep])
                module = ".".join(item for item in (prefix, module) if item)
            if module:
                imports.append((module, node.lineno))
    return imports


def _nearest_module(name: str, modules: set[str]) -> str | None:
    candidate = name
    while candidate:
        if candidate in modules:
            return candidate
        candidate = candidate.rpartition(".")[0]
    return None


def _strongly_connected_components(
    graph: dict[str, set[str]],
) -> list[list[str]]:
    index = 0
    stack: list[str] = []
    indices: dict[str, int] = {}
    lowlinks: dict[str, int] = {}
    on_stack: set[str] = set()
    result: list[list[str]] = []

    def visit(node: str) -> None:
        nonlocal index
        indices[node] = index
        lowlinks[node] = index
        index += 1
        stack.append(node)
        on_stack.add(node)
        for target in sorted(graph.get(node, set())):
            if target not in indices:
                visit(target)
                lowlinks[node] = min(lowlinks[node], lowlinks[target])
            elif target in on_stack:
                lowlinks[node] = min(lowlinks[node], indices[target])
        if lowlinks[node] == indices[node]:
            component: list[str] = []
            while True:
                item = stack.pop()
                on_stack.remove(item)
                component.append(item)
                if item == node:
                    break
            if len(component) > 1:
                result.append(sorted(component))

    for node in sorted(graph):
        if node not in indices:
            visit(node)
    return sorted(result)


def _forbidden_edge(source: Ownership, target: Ownership) -> str | None:
    if source.layer == "compatibility":
        return None
    if target.layer == "compatibility":
        return "canonical package imports compatibility layer"
    if LAYER_RANK[source.layer] < LAYER_RANK[target.layer]:
        return f"reverse layer dependency: {source.layer} -> {target.layer}"
    forbidden_stage_edges = {
        ("routing", "agent_brain"): "SAFE-Router cannot depend on Agent Brain",
        ("routing", "safety_checker"): "SAFE-Router cannot depend on Safety",
        ("agent_brain", "safety_checker"): "Agent Brain cannot depend on Safety",
        ("agent_brain", "composer"): "Agent Brain cannot depend on Composer",
        ("agent_brain", "final_gate"): "Agent Brain cannot depend on Final Gate",
        ("safety_checker", "composer"): "Safety cannot depend on Composer",
        ("safety_checker", "final_gate"): "Safety cannot depend on Final Gate",
        ("composer", "agent_brain"): "Composer cannot depend on Agent Brain",
        ("final_gate", "agent_brain"): "Final Gate cannot depend on Agent Brain",
    }
    return forbidden_stage_edges.get((source.stage, target.stage))


def _assignment_names(node: ast.AST) -> Iterable[str]:
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            if isinstance(target, ast.Name):
                yield target.id


def _is_true_literal(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def _python_real_world_true(path: Path) -> list[dict[str, Any]]:
    """Find executable True assignments while ignoring attack-fixture strings."""

    findings: list[dict[str, Any]] = []
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if (
                    isinstance(key, ast.Constant)
                    and key.value == "real_world_execution_allowed"
                    and _is_true_literal(value)
                ):
                    findings.append({"path": _relative(path), "line": node.lineno})
        elif isinstance(node, ast.keyword):
            if (
                node.arg == "real_world_execution_allowed"
                and _is_true_literal(node.value)
            ):
                findings.append({"path": _relative(path), "line": node.lineno})
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            value = node.value
            if not _is_true_literal(value):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(
                isinstance(target, ast.Name)
                and target.id == "real_world_execution_allowed"
                for target in targets
            ):
                findings.append({"path": _relative(path), "line": node.lineno})
    return findings


def _structured_real_world_true(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".json":
        value = json.loads(path.read_text(encoding="utf-8"))
    else:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    findings: list[dict[str, Any]] = []

    def visit(item: Any, location: str) -> None:
        if isinstance(item, dict):
            if item.get("real_world_execution_allowed") is True:
                findings.append({"path": _relative(path), "location": location})
            for key, child in item.items():
                visit(child, f"{location}.{key}")
        elif isinstance(item, list):
            for index, child in enumerate(item):
                visit(child, f"{location}[{index}]")

    visit(value, "$")
    return findings


def build_architecture_report(config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    files = _source_files()
    module_by_path = {_relative(path): _module_name(path) for path in files}
    path_by_module = {module: path for path, module in module_by_path.items()}
    modules = set(path_by_module)
    ownership_by_path: dict[str, Ownership] = {}
    ownership_issues: list[dict[str, Any]] = []

    for relative in sorted(module_by_path):
        matches = _ownership_matches(relative, config)
        if len(matches) != 1:
            ownership_issues.append(
                {
                    "path": relative,
                    "match_count": len(matches),
                    "owners": [item.owner for item in matches],
                }
            )
        elif matches:
            ownership_by_path[relative] = matches[0]

    forbidden: list[dict[str, Any]] = []
    legacy_imports: list[dict[str, Any]] = []
    llm_violations: list[dict[str, Any]] = []
    contract_sources: list[dict[str, Any]] = []
    owner_graph: dict[str, set[str]] = defaultdict(set)
    edges: list[dict[str, Any]] = []

    for path in files:
        relative = _relative(path)
        module = module_by_path[relative]
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        source_owner = ownership_by_path.get(relative)
        for node in ast.walk(tree):
            for name in _assignment_names(node):
                if name in CONTRACT_CONSTANTS:
                    contract_sources.append(
                        {"path": relative, "line": node.lineno, "name": name}
                    )
        for imported, line in _import_names(tree, module):
            if relative.startswith(CANONICAL_PREFIXES) and imported.startswith(
                LEGACY_PREFIXES
            ):
                legacy_imports.append(
                    {"path": relative, "line": line, "import": imported}
                )
            runtime_llm_import = imported.startswith("fire_agent_demo.shared.llm")
            provider_import = imported.startswith(PROVIDER_PREFIXES)
            if (
                relative.startswith("src/fire_agent_demo/runtime/")
                and (runtime_llm_import or provider_import)
                and not relative.startswith(
                    "src/fire_agent_demo/runtime/stages/decision/agent_brain/"
                )
            ):
                llm_violations.append(
                    {"path": relative, "line": line, "import": imported}
                )
            target_module = _nearest_module(imported, modules)
            if not target_module:
                continue
            target_path = path_by_module[target_module]
            target_owner = ownership_by_path.get(target_path)
            edges.append(
                {
                    "source": module,
                    "target": target_module,
                    "source_path": relative,
                    "target_path": target_path,
                }
            )
            if not source_owner or not target_owner:
                continue
            if source_owner.owner != target_owner.owner:
                owner_graph[source_owner.owner].add(target_owner.owner)
                owner_graph.setdefault(target_owner.owner, set())
            reason = _forbidden_edge(source_owner, target_owner)
            if reason:
                forbidden.append(
                    {
                        "source_path": relative,
                        "target_path": target_path,
                        "line": line,
                        "reason": reason,
                    }
                )

    cycles = _strongly_connected_components(owner_graph)
    registry_path = "src/fire_agent_demo/runtime/contracts/stage_registry.py"
    duplicate_contract_sources = [
        item for item in contract_sources if item["path"] != registry_path
    ]
    unsafe_true: list[dict[str, Any]] = []
    for root in (REPO_ROOT / "src", REPO_ROOT / "configs"):
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in {
                ".py",
                ".json",
                ".yaml",
                ".yml",
            }:
                continue
            try:
                if path.suffix.lower() == ".py":
                    unsafe_true.extend(_python_real_world_true(path))
                else:
                    unsafe_true.extend(_structured_real_world_true(path))
            except (SyntaxError, json.JSONDecodeError, yaml.YAMLError):
                # Syntax/schema validation is performed by dedicated gates. This
                # safety scan deliberately reports only parsed executable values.
                continue

    metrics = {
        "architecture_import_cycle_count": len(cycles),
        "forbidden_dependency_count": len(forbidden),
        "production_legacy_import_count": len(legacy_imports),
        "non_agent_brain_online_llm_import_count": len(llm_violations),
        "multi_stage_file_ownership_count": len(ownership_issues),
        "duplicate_stage_contract_source_count": len(duplicate_contract_sources),
        "real_world_execution_allowed_true_count": len(unsafe_true),
        "paid_api_calls": 0,
    }
    return {
        "schema_version": "architecture-convergence-m4-report-v1",
        "ownership_config": _relative(config_path),
        "production_python_file_count": len(files),
        "import_edge_count": len(edges),
        "metrics": metrics,
        "findings": {
            "import_cycles": cycles,
            "forbidden_dependencies": forbidden,
            "legacy_production_imports": legacy_imports,
            "llm_boundary_violations": llm_violations,
            "ownership_issues": ownership_issues,
            "duplicate_contract_sources": duplicate_contract_sources,
            "real_world_execution_true": unsafe_true,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = build_architecture_report(args.config.resolve())
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report["metrics"], indent=2, sort_keys=True))
    return 1 if any(report["metrics"].values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
