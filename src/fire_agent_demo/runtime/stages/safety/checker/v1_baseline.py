"""Controlled offline approximation of the pre-Deterministic-Safety-Assurance decision surface."""

from __future__ import annotations

from typing import Any


def run_safety_checker_v1_baseline(payload: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a v1 offline approximation, never an exact historical replay."""

    candidates = [
        item for item in payload.get("candidate_actions", []) if isinstance(item, dict)
    ]
    escp = payload.get("escp_decision") if isinstance(payload.get("escp_decision"), dict) else {}
    verification = escp.get("verification_result") if isinstance(escp.get("verification_result"), dict) else {}
    if not escp or not verification.get("plan_valid"):
        return {
            "status": "requires_revision",
            "decision_status": "unavailable_fail_closed",
            "approved_candidate_actions": [],
            "requires_human_confirmation": True,
            "real_world_execution_allowed": False,
        }
    proof_by_action = {
        str(item.get("action_id") or ""): item
        for item in payload.get("proof_carrying_supports", [])
        if isinstance(item, dict)
    }
    revision_ids = {
        str(item.get("action_id") or "")
        for item in candidates
        if proof_by_action.get(str(item.get("action_id") or ""), {}).get("support_status")
        in {"partial", "unsupported", "contradicted"}
    }
    approved = [
        item for item in candidates if str(item.get("action_id") or "") not in revision_ids
    ]
    requires_confirmation = bool(
        payload.get("requires_human_confirmation")
        or payload.get("blocked_actions")
        or payload.get("missing_confirmations")
    )
    decision = (
        "revision_required"
        if revision_ids
        else "approved_with_confirmation"
        if requires_confirmation
        else "approved"
    )
    return {
        "status": "requires_revision"
        if revision_ids
        else "pass_with_human_confirmation"
        if requires_confirmation
        else "pass",
        "decision_status": decision,
        "approved_candidate_actions": approved,
        "requires_human_confirmation": requires_confirmation,
        "real_world_execution_allowed": False,
        "assurance_certificate": None,
    }


__all__ = ["run_safety_checker_v1_baseline"]
