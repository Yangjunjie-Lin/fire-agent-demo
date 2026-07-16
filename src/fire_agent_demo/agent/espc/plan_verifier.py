"""Deterministic proof, allowlist, ordering and safety verifier."""

from __future__ import annotations

from typing import Any


def verify_plan(
    plan: dict[str, Any],
    *,
    supports: list[dict[str, Any]],
    action_catalog: list[dict[str, Any]],
    registry: dict[str, Any],
    mandatory_action_ids: list[str],
    forbidden_action_ids: list[str],
    blocked_action_ids: list[str],
    mandatory_confirmation_ids: list[str],
    minimum_support_score: float = 0.25,
) -> dict[str, Any]:
    catalog_ids = {str(item.get("action_id")) for item in action_catalog}
    ordered = [str(item) for item in plan.get("ordered_action_ids", [])]
    support_by_action = {str(item.get("action_id")): item for item in supports}
    missing_mandatory = sorted(set(mandatory_action_ids) - set(ordered))
    forbidden = sorted(set(ordered) & set(forbidden_action_ids))
    outside_catalog = sorted(set(ordered) - catalog_ids)
    unsupported = sorted(action_id for action_id in ordered if support_by_action.get(action_id, {}).get("support_score", 0) < minimum_support_score)
    stale_states, conflicting_states = [], []
    state_lookup = {str(item.get("state_id")): item for item in registry.get("states", []) if isinstance(item, dict)}
    for support in supports:
        for state_id in support.get("state_ids", []):
            state = state_lookup.get(str(state_id), {})
            if state.get("is_stale"):
                stale_states.append(str(state_id))
            if state.get("conflicts_with"):
                conflicting_states.append(str(state_id))
    blocked_selected = sorted(set(ordered) & set(blocked_action_ids))
    unmet_preconditions = []
    for dependency in plan.get("dependencies", []):
        for required in dependency.get("depends_on", []):
            if required not in ordered or ordered.index(required) > ordered.index(dependency["action_id"]):
                unmet_preconditions.append(f"{dependency['action_id']} depends_on {required}")
    requires_confirmation = bool(mandatory_confirmation_ids or stale_states or conflicting_states or blocked_selected)
    hard_errors = missing_mandatory + forbidden + outside_catalog + unsupported + stale_states + conflicting_states + blocked_selected + unmet_preconditions
    revision_allowed = bool(hard_errors) and not any((forbidden, outside_catalog, blocked_selected, stale_states, conflicting_states))
    return {"plan_valid": not hard_errors, "schema_valid": isinstance(plan.get("ordered_action_ids"), list), "missing_mandatory_actions": missing_mandatory, "forbidden_action_ids": forbidden + outside_catalog, "unsupported_action_ids": unsupported, "contradicted_action_ids": blocked_selected, "stale_state_ids": sorted(set(stale_states)), "conflicting_state_ids": sorted(set(conflicting_states)), "unmet_preconditions": unmet_preconditions, "revision_allowed": revision_allowed, "requires_human_confirmation": requires_confirmation, "verifier_decision": "accept" if not hard_errors else ("request_bounded_revision" if revision_allowed else ("require_human_confirmation" if requires_confirmation else "reject")), "real_world_execution_allowed": False}
