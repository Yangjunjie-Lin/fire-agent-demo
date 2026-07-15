"""Fail-closed final release gate for deterministic briefings."""

from __future__ import annotations

from typing import Any


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _citations(briefing: dict[str, Any]) -> list[dict[str, Any]]:
    evidence = _dict(briefing.get("evidence_basis"))
    result: list[dict[str, Any]] = []
    for item in _list(evidence.get("references")):
        if not isinstance(item, dict):
            continue
        evidence_id = str(item.get("source_id") or "")
        if evidence_id:
            result.append(
                {
                    "citation_id": f"CIT_{evidence_id}",
                    "evidence_id": evidence_id,
                    "source_id": evidence_id,
                    "supports_action_ids": list(
                        _list(item.get("supports_action_ids"))
                    ),
                    "supports_section": "assistive_or_blocked_actions",
                }
            )
    return result


def _gate_decision(
    *,
    canonical_input: dict[str, Any],
    routing_plan: dict[str, Any],
    risk_assessment: dict[str, Any],
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
    final_release_threshold: float,
) -> tuple[str, bool, str]:
    safety_status = str(safety_result.get("status") or "unavailable")
    if safety_status not in {"pass", "pass_with_warnings", "pass_with_human_confirmation"}:
        return "blocked_by_safety_checker", False, "Safety Checker did not pass."

    risk_level = str(risk_assessment.get("risk_level") or "unknown").lower()
    if risk_level in {"critical", "prohibited_auto", "unknown"}:
        return "awaiting_human_confirmation", False, "Risk level prevents soft release."

    degradation = _dict(canonical_input.get("degradation_requirements"))
    routing_degraded = _dict(routing_plan.get("degraded_mode"))
    if degradation.get("soft_release_prohibited") or routing_degraded.get(
        "soft_release_prohibited"
    ):
        return (
            "awaiting_human_confirmation",
            False,
            "Low parse confidence or degraded routing prohibits soft release.",
        )

    pending = [
        item
        for item in _list(hitl_result.get("confirmation_tasks"))
        if isinstance(item, dict)
        and str(item.get("status") or "pending") in {"pending", "unknown"}
    ]
    hitl_status = str(hitl_result.get("status") or "unavailable")
    if pending or hitl_status not in {
        "human_confirmed",
        "human_confirmation_not_required",
    }:
        return "awaiting_human_confirmation", False, "HITL requirements are unresolved."

    confidence = risk_assessment.get("confidence_score")
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
        return "awaiting_human_confirmation", False, "Risk confidence is unavailable."
    if float(confidence) < final_release_threshold:
        return (
            "awaiting_human_confirmation",
            False,
            "Risk confidence is below the deterministic final release threshold.",
        )
    return (
        "safety_bounded_briefing_ready",
        True,
        "Safety, HITL, confidence, and degraded-mode checks passed.",
    )


def apply_final_gate(
    *,
    briefing: dict[str, Any],
    display_text: str,
    canonical_input: dict[str, Any],
    routing_plan: dict[str, Any],
    risk_assessment: dict[str, Any],
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
    final_release_threshold: float = 0.50,
) -> dict[str, Any]:
    status, allowed, reason = _gate_decision(
        canonical_input=canonical_input,
        routing_plan=routing_plan,
        risk_assessment=risk_assessment,
        safety_result=safety_result,
        hitl_result=hitl_result,
        final_release_threshold=float(final_release_threshold),
    )
    return {
        "stage": "deterministic_final_gate_v1",
        "mode": "fail_closed_deterministic_release",
        "final_status": status,
        "final_response_allowed": allowed,
        "real_world_execution_allowed": False,
        "final_release_threshold": float(final_release_threshold),
        "gate_reason": reason,
        "citations": _citations(briefing),
        "final_response": briefing,
        "display_text": display_text,
    }

