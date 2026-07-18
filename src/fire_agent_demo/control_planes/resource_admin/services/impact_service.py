from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.resource_admin.services.common import open_repository


INFORMATIONAL_RELATIONS = {"MENTIONS", "CONNECTS", "HAS_QUALITY_ISSUE"}


class ImpactService:
    def __init__(self, database_path: Path | str):
        self.repository = open_repository(database_path)

    def inspect(self, asset_id: str, depth: int = 2) -> dict[str, Any]:
        if depth < 0:
            raise ValueError("depth must be >= 0")
        asset = self.repository.get_asset(asset_id)
        if asset is None:
            raise KeyError(f"unknown asset_id: {asset_id}")
        assets = {item["asset_id"]: item for item in self.repository.list_assets()}
        relations = self.repository.list_relations()
        adjacency: dict[str, list[tuple[str, dict[str, Any], str]]] = defaultdict(list)
        for relation in relations:
            adjacency[relation["source_asset_id"]].append((relation["target_asset_id"], relation, "downstream"))
            adjacency[relation["target_asset_id"]].append((relation["source_asset_id"], relation, "upstream"))
        paths: dict[str, dict[str, Any]] = {
            asset_id: {"distance": 0, "path": [asset_id], "direction": "self", "relations": []}
        }
        queue = deque([asset_id])
        while queue:
            current = queue.popleft()
            current_path = paths[current]
            if current_path["distance"] >= depth:
                continue
            for neighbor, relation, direction in sorted(adjacency[current], key=lambda item: (item[0], item[1]["relation_id"])):
                if neighbor in paths:
                    continue
                relation_type = relation["relation_type"]
                paths[neighbor] = {
                    "distance": current_path["distance"] + 1,
                    "path": [*current_path["path"], relation_type, neighbor],
                    "direction": direction if current == asset_id else "transitive",
                    "relations": [*current_path["relations"], relation_type],
                }
                queue.append(neighbor)

        def impact_item(target_id: str) -> dict[str, Any]:
            info = paths[target_id]
            target = assets[target_id]
            informational = bool(info["relations"]) and all(item in INFORMATIONAL_RELATIONS for item in info["relations"])
            return {
                "asset_id": target_id,
                "asset_type": target["asset_type"],
                "distance": info["distance"],
                "path": info["path"],
                "impact_kind": "informational" if informational else ("direct" if info["distance"] == 1 else "transitive"),
                "reason": self._reason(asset, target, info["relations"]),
            }

        impacts = [impact_item(item) for item in paths if item != asset_id and item in assets]
        by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in impacts:
            by_type[item["asset_type"]].append(item)
        for values in by_type.values():
            values.sort(key=lambda item: (item["distance"], item["asset_id"]))

        direct_upstream = [impact_item(rel["source_asset_id"]) for rel in relations if rel["target_asset_id"] == asset_id and rel["source_asset_id"] in paths]
        direct_downstream = [impact_item(rel["target_asset_id"]) for rel in relations if rel["source_asset_id"] == asset_id and rel["target_asset_id"] in paths]
        quality = self.repository.list_quality_issues(asset_id=asset_id)
        recommendations = []
        if by_type["rule"] or by_type["safety_constraint"]:
            recommendations.append("review affected rule and safety-constraint bindings")
        if by_type["resource_bundle"]:
            recommendations.append("revalidate affected resource bundles")
        if by_type["experiment_run"]:
            recommendations.append("consider rerunning affected experiments; no rerun was started")
        if by_type["evaluation_report"] or by_type["freeze_snapshot"]:
            recommendations.append("review reports and freeze evidence for possible staleness")
        return {
            "asset": asset,
            "depth": depth,
            "direct_upstream": sorted(direct_upstream, key=lambda item: item["asset_id"]),
            "direct_downstream": sorted(direct_downstream, key=lambda item: item["asset_id"]),
            "affected_rules": sorted([*by_type["rule"], *by_type["safety_constraint"], *by_type["sop_template"]], key=lambda item: (item["distance"], item["asset_id"])),
            "affected_evidence": by_type["evidence_chunk"],
            "affected_triples": by_type["kg_triple"],
            "affected_actions": by_type["action_definition"],
            "affected_bundles": by_type["resource_bundle"],
            "affected_experiments": by_type["experiment_run"],
            "affected_reports": by_type["evaluation_report"],
            "affected_freezes": by_type["freeze_snapshot"],
            "quality_issues": quality,
            "recommended_actions": recommendations,
            "related_rules": sorted(item["asset_id"] for item in by_type["rule"]),
            "related_evidence": sorted(item["asset_id"] for item in by_type["evidence_chunk"]),
            "related_triples": sorted(item["asset_id"] for item in by_type["kg_triple"]),
            "recommendation_only": True,
            "automatic_rerun": False,
            "automatic_delete": False,
        }

    @staticmethod
    def _reason(source: dict[str, Any], target: dict[str, Any], relations: list[str]) -> str:
        relation_text = " -> ".join(relations) if relations else "explicit relation"
        return f"changed {source['asset_type']} reaches {target['asset_type']} through {relation_text}"
