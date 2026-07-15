from __future__ import annotations

import hashlib
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.resource_admin.constants import GRAPH_PREFIXES, GRAPH_SCHEMA_VERSION
from fire_agent_demo.resource_admin.services.common import open_repository
from fire_agent_demo.resource_admin.storage.repository import canonical_json


VIEW_TYPES = {
    "lineage": {"source", "source_document", "document_version", "clean_text", "evidence_chunk", "rule", "kg_triple"},
    "rule-evidence": {"source", "evidence_chunk", "rule", "safety_constraint", "sop_template", "kg_triple"},
    "bundle": {"resource_bundle", "rule", "safety_constraint", "sop_template", "evidence_chunk", "kg_triple", "dynamic_state_schema", "dynamic_state_snapshot"},
    "review": {"raw_asset", "review_item", "source"},
    "experiment": {"dataset", "experiment_run", "resource_bundle", "runtime_config", "evaluation_report", "freeze_snapshot"},
    "quality": set(),
    "all": set(),
}


def graph_node_id(asset: dict[str, Any]) -> str:
    prefix = GRAPH_PREFIXES.get(str(asset["asset_type"]), str(asset["asset_type"]))
    asset_id = str(asset["asset_id"])
    return asset_id if asset_id.startswith(prefix + ":") else f"{prefix}:{asset_id}"


class GraphService:
    def __init__(self, database_path: Path | str): self.repository = open_repository(database_path)

    def query(self, *, view: str = "all", root_asset_id: str | None = None, bundle_id: str | None = None, review_status: str | None = None, resource_layer: str | None = None, asset_type: str | None = None, quality_severity: str | None = None, depth: int = 2, max_nodes: int = 500) -> dict[str, Any]:
        if view not in VIEW_TYPES:
            raise ValueError(f"unknown graph view: {view}")
        if depth < 0 or max_nodes < 1:
            raise ValueError("depth must be >= 0 and max_nodes must be >= 1")
        assets = {item["asset_id"]: item for item in self.repository.list_assets(asset_type=asset_type, resource_layer=resource_layer, review_status=review_status)}
        allowed_types = VIEW_TYPES[view]
        if allowed_types: assets = {key: value for key, value in assets.items() if value["asset_type"] in allowed_types}
        relations = self.repository.list_relations()
        seeds: set[str] = set()
        if bundle_id:
            seeds.add(bundle_id)
            seeds.update(item["asset_id"] for item in self.repository.bundle_members(bundle_id))
        if root_asset_id:
            seeds.add(self._resolve_asset_id(root_asset_id, assets))
        if seeds:
            selected = self._walk(seeds, relations, depth)
            assets = {key: value for key, value in assets.items() if key in selected}
        if view == "quality" or quality_severity:
            quality = self.repository.list_quality_issues(severity=quality_severity)
            quality_asset_ids = {str(issue["asset_id"]) for issue in quality if issue.get("asset_id")}
            assets = {key: value for key, value in assets.items() if key in quality_asset_ids}
            nodes = [self._node(item) for item in assets.values()]
            issue_nodes, issue_edges = [], []
            for issue in quality:
                if issue.get("asset_id") not in assets: continue
                issue_id = str(issue["issue_id"])
                issue_nodes.append({"id": issue_id, "asset_id": issue_id, "type": "quality_issue", "layer": None, "label": issue["message"], "review_status": issue["status"], "formal_eligible": False, "metadata": issue})
                issue_edges.append({"id": "quality-edge:" + hashlib.sha256(f"{issue['asset_id']}:{issue_id}".encode()).hexdigest()[:20], "source": graph_node_id(assets[issue["asset_id"]]), "target": issue_id, "type": "HAS_QUALITY_ISSUE", "metadata": {"severity": issue["severity"]}})
            nodes.extend(issue_nodes)
        else:
            nodes = [self._node(item) for item in assets.values()]
            issue_edges = []
        nodes = sorted(nodes, key=lambda item: item["id"])
        total = len(nodes)
        nodes = nodes[:max_nodes]
        retained = {item["id"] for item in nodes}
        asset_graph_ids = {asset_id: graph_node_id(item) for asset_id, item in assets.items()}
        edges = [{"id": item["relation_id"], "source": asset_graph_ids[item["source_asset_id"]], "target": asset_graph_ids[item["target_asset_id"]], "type": item["relation_type"], "metadata": item.get("provenance_json") or {}} for item in relations if item["source_asset_id"] in asset_graph_ids and item["target_asset_id"] in asset_graph_ids]
        edges = sorted([*edges, *issue_edges], key=lambda item: item["id"])
        edges = [item for item in edges if item["source"] in retained and item["target"] in retained]
        latest = self.repository.latest_build() or {}
        filters = {key: value for key, value in {"root_asset_id": root_asset_id, "bundle_id": bundle_id, "review_status": review_status, "resource_layer": resource_layer, "asset_type": asset_type, "quality_severity": quality_severity, "depth": depth, "max_nodes": max_nodes}.items() if value is not None}
        payload = {"schema_version": GRAPH_SCHEMA_VERSION, "generated_at": datetime.now(timezone.utc).isoformat(), "index_build_id": latest.get("build_id"), "view": view, "filters": filters, "truncated": total > max_nodes, "omitted_node_count": max(0, total - max_nodes), "nodes": nodes, "edges": edges, "summary": {"node_count": len(nodes), "edge_count": len(edges), "total_matching_nodes": total}}
        payload["resource_admin_graph_sha256"] = self.canonical_sha(payload)
        return payload

    @staticmethod
    def canonical_sha(payload: dict[str, Any]) -> str:
        stable = {key: value for key, value in payload.items() if key not in {"generated_at", "resource_admin_graph_sha256"}}
        return hashlib.sha256(canonical_json(stable).encode("utf-8")).hexdigest()

    @staticmethod
    def _node(asset: dict[str, Any]) -> dict[str, Any]:
        return {"id": graph_node_id(asset), "asset_id": asset["asset_id"], "type": asset["asset_type"], "layer": asset.get("resource_layer"), "label": asset.get("title") or asset["asset_id"], "review_status": asset.get("review_status"), "formal_eligible": bool(asset.get("formal_eligible")), "metadata": asset.get("metadata_json") or {}}

    @staticmethod
    def _walk(seeds: set[str], relations: list[dict[str, Any]], depth: int) -> set[str]:
        adjacency: dict[str, set[str]] = defaultdict(set)
        for relation in relations:
            adjacency[relation["source_asset_id"]].add(relation["target_asset_id"])
            adjacency[relation["target_asset_id"]].add(relation["source_asset_id"])
        visited = set(seeds); queue = deque((seed, 0) for seed in sorted(seeds))
        while queue:
            node, level = queue.popleft()
            if level >= depth: continue
            for neighbor in sorted(adjacency[node]):
                if neighbor not in visited:
                    visited.add(neighbor); queue.append((neighbor, level + 1))
        return visited

    @staticmethod
    def _resolve_asset_id(value: str, assets: dict[str, dict[str, Any]]) -> str:
        if value in assets: return value
        if ":" in value and value.split(":", 1)[1] in assets: return value.split(":", 1)[1]
        raise KeyError(f"unknown root asset_id: {value}")
