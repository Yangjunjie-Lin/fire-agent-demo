from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from fire_agent_demo.resource_admin.services.common import open_repository


class ImpactService:
    def __init__(self, database_path: Path | str): self.repository = open_repository(database_path)

    def inspect(self, asset_id: str, depth: int = 2) -> dict[str, Any]:
        asset = self.repository.get_asset(asset_id)
        if asset is None: raise KeyError(f"unknown asset_id: {asset_id}")
        relations = self.repository.list_relations()
        upstream = [item for item in relations if item["target_asset_id"] == asset_id]
        downstream = [item for item in relations if item["source_asset_id"] == asset_id]
        adjacency: dict[str, set[str]] = defaultdict(set)
        for item in relations:
            adjacency[item["source_asset_id"]].add(item["target_asset_id"]); adjacency[item["target_asset_id"]].add(item["source_asset_id"])
        visited = {asset_id}; queue = deque([(asset_id, 0)])
        while queue:
            current, level = queue.popleft()
            if level >= depth: continue
            for neighbor in sorted(adjacency[current]):
                if neighbor not in visited: visited.add(neighbor); queue.append((neighbor, level + 1))
        related = [item for item in self.repository.list_assets() if item["asset_id"] in visited]
        by_type = defaultdict(list)
        for item in related: by_type[item["asset_type"]].append(item["asset_id"])
        memberships = [item for item in self.repository.bundle_members() if item["asset_id"] in visited or item["bundle_id"] in visited]
        bundle_ids = sorted({item["bundle_id"] for item in memberships} | set(by_type["resource_bundle"]))
        experiments = [item for item in self.repository.list_experiments() if item.get("bundle_id") in bundle_ids or item["run_id"] in visited]
        reports = sorted({rel["target_asset_id"] for rel in relations if rel["relation_type"] == "PRODUCES_REPORT" and rel["source_asset_id"] in {item["run_id"] for item in experiments}})
        return {"asset": asset, "depth": depth, "direct_upstream": upstream, "direct_downstream": downstream, "related_rules": sorted(by_type["rule"]), "related_evidence": sorted(by_type["evidence_chunk"]), "related_triples": sorted(by_type["kg_triple"]), "bundles": bundle_ids, "experiments": experiments, "reports_recommended_stale": reports, "quality_issues": self.repository.list_quality_issues(asset_id=asset_id), "review_status": asset.get("review_status"), "recommendation_only": True, "automatic_rerun": False, "automatic_delete": False}
