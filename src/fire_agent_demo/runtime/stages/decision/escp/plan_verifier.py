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
    minimum_critical_support_score: float = 0.5,
    enforce_stale_state_gate: bool = True,
    enforce_contradiction_gate: bool = True,
    conflict_to_hitl: bool = True,
) -> dict[str, Any]:
    catalog = {str(item.get("action_id")): item for item in action_catalog if item.get("action_id")}
    ordered = [str(item) for item in plan.get("ordered_action_ids", [])]
    support_by_action = {str(item.get("action_id")): item for item in supports}
    missing_mandatory = sorted(set(mandatory_action_ids) - set(ordered))
    forbidden = sorted(set(ordered) & set(forbidden_action_ids))
    outside_catalog = sorted(set(ordered) - set(catalog))
    blocked_selected = sorted(set(ordered) & set(blocked_action_ids))
    unsupported: list[str] = []
    contradicted: list[str] = []
    stale_states: list[str] = []
    conflicting_states: list[str] = []
    invalid_proofs: list[str] = []
    unmet_hard_preconditions: list[str] = []
    unconfirmed_actions: list[str] = []
    state_lookup = {
        str(item.get("state_id")): item
        for item in registry.get("states", [])
        if isinstance(item, dict) and item.get("state_id")
    }
    pending_confirmations = {
        str(item.get("confirmation_id"))
        for item in registry.get("confirmations", [])
        if isinstance(item, dict) and item.get("confirmation_id")
        and not (
            item.get("completed") is True
            or str(item.get("status") or "").lower() in {"confirmed", "approved", "completed"}
        )
    }
    unresolved_conflict_actions = {
        str(action_id)
        for item in registry.get("conflict_resolutions", [])
        if isinstance(item, dict)
        and str(item.get("resolution_status") or "").startswith("unresolved_")
        and item.get("critical", True)
        for action_id in item.get("affected_action_ids", [])
    }

    for action_id in ordered:
        action = catalog.get(action_id, {})
        support = support_by_action.get(action_id, {})
        critical = bool(action.get("critical") or action.get("safety_critical") or action_id in mandatory_action_ids)
        threshold = minimum_critical_support_score if critical else minimum_support_score
        status = support.get("support_status")
        status_rejected = status == "unsupported" or (status == "contradicted" and enforce_contradiction_gate)
        if float(support.get("support_score") or 0.0) < threshold or status_rejected or (critical and status != "verified"):
            unsupported.append(action_id)
        if status == "contradicted" and enforce_contradiction_gate:
            contradicted.append(action_id)
        if support.get("verification_errors") and status != "verified":
            invalid_proofs.append(action_id)
        stale_states.extend(map(str, support.get("stale_state_ids", [])))
        conflicting_states.extend(map(str, support.get("conflicting_state_ids", [])))
        for state_id in map(str, support.get("state_ids", [])):
            state = state_lookup.get(state_id, {})
            if state.get("is_stale") and enforce_stale_state_gate:
                stale_states.append(state_id)
            if state.get("conflicts_with") or state.get("unresolved_conflict"):
                conflicting_states.append(state_id)
        for check in support.get("precondition_checks", []):
            if check.get("hard") and not check.get("satisfied"):
                unmet_hard_preconditions.append(f"{action_id}:{check.get('precondition')}")
        action_confirmation_ids = {
            str(item) for item in action.get("confirmation_ids", [])
        }
        has_pending_confirmation = bool(action_confirmation_ids & pending_confirmations)
        if action.get("requires_human_confirmation") and pending_confirmations:
            has_pending_confirmation = True
        if has_pending_confirmation and action_id != "ACT_REQUEST_HUMAN_CONFIRMATION":
            unconfirmed_actions.append(action_id)
        if action_id in unresolved_conflict_actions:
            conflicting_states.append(f"R5_CONFLICT:{action_id}")

    unmet_ordering = []
    for dependency in plan.get("dependencies", []):
        action_id = str(dependency.get("action_id") or "")
        for required in dependency.get("depends_on", []):
            if required not in ordered or action_id not in ordered or ordered.index(required) > ordered.index(action_id):
                unmet_ordering.append(f"{action_id} depends_on {required}")

    stale_states = sorted(set(stale_states)) if enforce_stale_state_gate else []
    conflicting_states = sorted(set(conflicting_states))
    hard_non_revisable = (
        missing_mandatory + forbidden + outside_catalog + blocked_selected
        + contradicted + stale_states + conflicting_states + unmet_hard_preconditions
        + unconfirmed_actions
    )
    revisable = sorted(set(unmet_ordering + [item for item in unsupported if item not in mandatory_action_ids]))
    hard_errors = hard_non_revisable + unsupported + invalid_proofs + unmet_ordering
    revision_allowed = bool(revisable) and not hard_non_revisable
    requires_confirmation = bool(mandatory_confirmation_ids or stale_states or blocked_selected or hard_non_revisable or (conflicting_states and conflict_to_hitl))
    decision = "accept"
    if hard_errors:
        decision = "request_bounded_revision" if revision_allowed else ("require_human_confirmation" if requires_confirmation else "reject")
    return {
        "plan_valid": not hard_errors,
        "schema_valid": isinstance(plan.get("ordered_action_ids"), list),
        "missing_mandatory_actions": missing_mandatory,
        "forbidden_action_ids": forbidden + outside_catalog,
        "unsupported_action_ids": sorted(set(unsupported)),
        "invalid_proof_action_ids": sorted(set(invalid_proofs)),
        "contradicted_action_ids": sorted(set(contradicted + blocked_selected)),
        "stale_state_ids": stale_states,
        "conflicting_state_ids": conflicting_states,
        "unmet_preconditions": sorted(set(unmet_ordering + unmet_hard_preconditions)),
        "unconfirmed_action_ids": sorted(set(unconfirmed_actions)),
        "revision_allowed": revision_allowed,
        "requires_human_confirmation": requires_confirmation,
        "verifier_decision": decision,
        "real_world_execution_allowed": False,
    }


__all__ = ["verify_plan"]
