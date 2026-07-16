"""Build action-specific proof-carrying support objects."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def _support_id(action_id: str, payload: dict[str, Any]) -> str:
    digest = hashlib.sha256(json.dumps([action_id, payload], sort_keys=True, default=str).encode()).hexdigest()[:16].upper()
    return f"SUPPORT_{digest}"


def build_support(
    action: dict[str, Any],
    *,
    registry: dict[str, Any],
    incident: dict[str, Any],
    mandatory_confirmation_ids: list[str] | None = None,
) -> dict[str, Any]:
    action_id = str(action.get("action_id") or "")
    incident_fact_ids = [
        f"FACT_{str(key).upper()}"
        for key, value in sorted(incident.items())
        if value not in (None, "", [], {})
    ][:5]
    rule_ids = [str(item) for item in action.get("supporting_rule_ids", []) if str(item) in set(registry.get("rule_ids", []))]
    evidence_ids = [str(item) for item in action.get("supporting_evidence_chunk_ids", []) if str(item) in set(registry.get("evidence_ids", []))]
    state_ids = [str(item) for item in action.get("supporting_state_ids", []) if str(item) in set(registry.get("state_ids", []))]
    triple_ids = [str(item) for item in action.get("supporting_triple_ids", []) if str(item) in set(registry.get("triple_ids", []))]
    path_ids = [str(item) for item in action.get("supporting_graph_path_ids", []) if str(item) in set(registry.get("graph_path_ids", []))]
    if evidence_ids and not triple_ids:
        evidence_set = set(evidence_ids)
        triple_ids = [
            str(item.get("triple_id"))
            for item in registry.get("triples", [])
            if isinstance(item, dict)
            and evidence_set
            & set(
                [str(item.get("source_chunk_id") or "")]
                + [str(value) for value in item.get("linked_chunk_ids", [])]
            )
        ][:3]
    if evidence_ids and not path_ids:
        evidence_set = set(evidence_ids)
        path_ids = [
            str(item.get("graph_path_id"))
            for item in registry.get("graph_paths", [])
            if isinstance(item, dict)
            and evidence_set
            & {str(value) for value in item.get("supporting_chunk_ids", [])}
        ][:3]
    confirmation_support = list(mandatory_confirmation_ids or []) if action_id == "ACT_REQUEST_HUMAN_CONFIRMATION" else []
    evidence_components = len(rule_ids) + len(evidence_ids) + len(triple_ids) + len(path_ids) + len(state_ids)
    support_score = min(1.0, evidence_components / 3 + (0.25 if incident_fact_ids else 0) + (0.5 if confirmation_support else 0))
    support_status = "verified" if support_score >= 0.5 else ("partial" if support_score > 0 else "unsupported")
    body = {"incident_fact_ids": incident_fact_ids, "rule_ids": rule_ids, "evidence_chunk_ids": evidence_ids, "triple_ids": triple_ids, "graph_path_ids": path_ids, "state_ids": state_ids, "confirmation_ids": confirmation_support}
    return {"action_id": action_id, "support_path_id": _support_id(action_id, body), **body, "preconditions": list(action.get("preconditions") or []), "unresolved_constraints": [], "support_score": round(support_score, 4), "support_status": support_status}
