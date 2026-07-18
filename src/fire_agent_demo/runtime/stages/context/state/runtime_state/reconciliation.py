"""Multi-source state reconciliation that preserves high-risk conflict."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from fire_agent_demo.runtime.stages.context.state.runtime_state.temporal import with_freshness


def resolve_dynamic_conflict(
    observations: list[dict[str, Any]],
    *,
    high_risk: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    if not observations:
        return {"entity_id": "", "resolved_status": "unknown", "resolution_status": "unresolved", "selected_state_ids": [], "rejected_state_ids": [], "conflict_type": "missing_state", "requires_human_confirmation": high_risk, "reason": "no_observations"}
    fresh = [with_freshness(item, now=now) for item in observations if item.get("review_status") != "rejected"]
    usable = [item for item in fresh if not item["is_stale"]]
    entity_id = str(observations[0].get("entity_id") or "")
    if not usable:
        return {"entity_id": entity_id, "resolved_status": "unknown", "resolution_status": "unresolved", "selected_state_ids": [], "rejected_state_ids": [str(item.get("state_id")) for item in observations], "conflict_type": "all_stale_or_rejected", "requires_human_confirmation": high_risk, "reason": "state_refresh_required"}
    by_status: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in usable:
        by_status[str(item.get("status") or "unknown")].append(item)
    if len(by_status) == 1:
        selected = usable
        return {"entity_id": entity_id, "resolved_status": next(iter(by_status)), "resolution_status": "resolved", "selected_state_ids": [str(item["state_id"]) for item in selected], "rejected_state_ids": [], "conflict_type": "none", "requires_human_confirmation": False, "reason": "sources_agree"}

    verified_groups = {status: items for status, items in by_status.items() if sum(item.get("review_status") == "verified" for item in items) >= 2}
    if len(verified_groups) == 1 and not high_risk:
        status, selected = next(iter(verified_groups.items()))
        rejected = [item for other_status, items in by_status.items() if other_status != status for item in items]
        return {"entity_id": entity_id, "resolved_status": status, "resolution_status": "resolved", "selected_state_ids": [str(item["state_id"]) for item in selected], "rejected_state_ids": [str(item["state_id"]) for item in rejected], "conflict_type": "multi_source_disagreement", "requires_human_confirmation": False, "reason": "independent_verified_consensus"}
    return {"entity_id": entity_id, "resolved_status": "unknown", "resolution_status": "unresolved", "selected_state_ids": [], "rejected_state_ids": [], "conflict_type": "multi_source_disagreement", "requires_human_confirmation": True, "reason": "refresh_or_human_confirmation_required"}
