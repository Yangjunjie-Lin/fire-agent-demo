"""Release visibility lattice owned by the Release Assurance Gate."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.output.contracts.content_models import VisibilityClass
from fire_agent_demo.runtime.stages.output.final_gate.models import ReleaseStatus


def classify_release_status(projection: dict[str, Any]) -> ReleaseStatus:
    if not projection.get("authority_valid") or not projection.get("hitl_receipt_valid"):
        return ReleaseStatus.UNAVAILABLE_FAIL_CLOSED
    safety_status = str(projection.get("safety_decision_status") or "")
    if safety_status in {"blocked", "unavailable_fail_closed"}:
        return ReleaseStatus.BLOCKED_BY_SAFETY
    if safety_status == "revision_required":
        return ReleaseStatus.ACTION_BRIEFING_WITHHELD
    if safety_status == "approved_with_confirmation" and not projection.get(
        "hitl_release_eligible"
    ):
        return ReleaseStatus.AWAITING_HUMAN_CONFIRMATION
    if projection.get("conditionally_approved_actions") and projection.get(
        "hitl_release_eligible"
    ):
        return ReleaseStatus.RELEASED_WITH_DISCLOSURES
    if safety_status == "approved":
        return ReleaseStatus.RELEASED
    return ReleaseStatus.UNAVAILABLE_FAIL_CLOSED


def select_visible_content_units(
    units: list[dict[str, Any]],
    *,
    projection: dict[str, Any],
    release_status: ReleaseStatus,
    citation_supported_action_ids: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Selectively disclose units. Final Gate can only remove units."""

    visible: list[dict[str, Any]] = []
    omitted: list[dict[str, Any]] = []
    reasons: set[str] = set()
    action_release_allowed = release_status in {
        ReleaseStatus.RELEASED,
        ReleaseStatus.RELEASED_WITH_DISCLOSURES,
    }
    conditional_allowed = bool(projection.get("hitl_release_eligible"))
    critical_risk = projection.get("risk_level") in {
        "high",
        "critical",
        "prohibited_auto",
    }
    known = {item.value for item in VisibilityClass}
    for unit in units:
        visibility = str(unit.get("visibility_class") or "")
        if visibility not in known:
            reasons.add("unknown_visibility_class")
            omitted.append(unit)
            continue
        action_id = unit.get("action_id")
        allowed = False
        if visibility in {
            VisibilityClass.INTERNAL_AUDIT_ONLY.value,
            VisibilityClass.WITHHELD_REVISION.value,
            VisibilityClass.WITHHELD_HARD_BLOCK.value,
            VisibilityClass.WITHHELD_INTEGRITY_FAILURE.value,
        }:
            allowed = False
        elif visibility == VisibilityClass.PUBLIC_SAFE.value:
            allowed = unit.get("claim_type") != "approved_action" or action_release_allowed
        elif visibility == VisibilityClass.PUBLIC_PROHIBITION_NOTICE.value:
            allowed = True
        elif visibility == VisibilityClass.PUBLIC_AFTER_HITL.value:
            allowed = action_release_allowed and conditional_allowed
        if action_id and critical_risk and action_id not in citation_supported_action_ids:
            allowed = False
            reasons.add("critical_action_missing_resolvable_citation")
        if allowed:
            visible.append(unit)
        else:
            omitted.append(unit)
    return visible, omitted, sorted(reasons)


__all__ = ["classify_release_status", "select_visible_content_units"]
