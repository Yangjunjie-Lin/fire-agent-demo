from __future__ import annotations

import hashlib
from typing import Any, Iterable

from fire_agent_demo.control_planes.resource_admin.models import QualityIssue, Relation
from fire_agent_demo.control_planes.resource_admin.indexing.asset_indexer import stable_issue_id
from fire_agent_demo.control_planes.resource_admin.storage.repository import canonical_json


def stable_relation_id(source: str, relation_type: str, target: str, provenance: dict[str, Any] | None = None) -> str:
    digest = hashlib.sha256(canonical_json([source, relation_type, target, provenance or {}]).encode("utf-8")).hexdigest()
    return "relation:" + digest[:24]


class RelationBuilder:
    def build(self, hints: Iterable[dict[str, Any]], asset_ids: set[str]) -> tuple[list[Relation], list[QualityIssue]]:
        relations: dict[str, Relation] = {}
        issues: list[QualityIssue] = []
        for hint in sorted(hints, key=lambda item: canonical_json(item)):
            source, target = str(hint["source"]), str(hint["target"])
            relation_type = str(hint["type"])
            if source not in asset_ids or target not in asset_ids:
                issue_type = "dangling_triple_source" if relation_type == "DERIVED_FROM" and source.startswith("TRIPLE") else "missing_relation_endpoint"
                missing = source if source not in asset_ids else target
                issues.append(QualityIssue(stable_issue_id(issue_type, source, missing), issue_type, "high", source if source in asset_ids else None, f"relation endpoint does not exist: {missing}", related_asset_id=missing, details={"relation_type": relation_type, "provenance": hint.get("provenance") or {}}))
                continue
            provenance = dict(hint.get("provenance") or {})
            relation_id = stable_relation_id(source, relation_type, target, provenance)
            relations[relation_id] = Relation(relation_id, source, relation_type, target, hint.get("confidence"), hint.get("review_status"), provenance)
        return sorted(relations.values(), key=lambda item: item.relation_id), sorted(issues, key=lambda item: item.issue_id)
