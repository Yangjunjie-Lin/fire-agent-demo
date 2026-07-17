"""Deterministic conflict-to-control-action mapping."""

from __future__ import annotations


def map_conflict(conflict_type: str, *, critical: bool = False) -> dict[str, object]:
    mapping = {
        "rule_conflict": ("require_confirmation", True),
        "evidence_contradiction": ("re-retrieve", critical),
        "stale_state": ("refresh_state", critical),
        "dynamic_state_conflict": ("refresh_state", True),
        "missing_critical_state": ("block_action", True),
        "retrieval_disagreement": ("re-retrieve", critical),
        "plan_disagreement": ("require_confirmation", True),
        "low_support_coverage": ("degrade_output", critical),
        "ood_capability_gap": ("fail_closed", True),
    }
    action, confirmation = mapping.get(conflict_type, ("fail_closed", True))
    return {"conflict_type": conflict_type, "control_action": action, "requires_human_confirmation": confirmation, "llm_decision_allowed": False}
