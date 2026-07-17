"""Fail-closed final release gate for deterministic briefings."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.composition.identifier_formatter import copy_records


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
    canonical_safety_status = safety_result.get("decision_status")
    if canonical_safety_status is not None:
        if canonical_safety_status not in {
            "approved",
            "approved_with_confirmation",
        }:
            return "blocked_by_safety_checker", False, "Safety Checker did not approve this action set."
    else:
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
    output_language: str = "zh-CN",
) -> dict[str, Any]:
    status, allowed, reason = _gate_decision(
        canonical_input=canonical_input,
        routing_plan=routing_plan,
        risk_assessment=risk_assessment,
        safety_result=safety_result,
        hitl_result=hitl_result,
        final_release_threshold=float(final_release_threshold),
    )
    if allowed:
        user_visible_response = {
            "display_text": display_text,
            "visible_actions": copy_records(briefing.get("assistive_actions")),
            "visible_blocked_actions": copy_records(
                briefing.get("blocked_actions")
            ),
            "pending_confirmations": copy_records(
                briefing.get("pending_confirmations")
            ),
            "safety_notice": (
                "This is an assistive briefing; real-world execution remains prohibited."
                if output_language == "en"
                else "本简报仅供辅助研判；系统始终禁止现实世界自动执行。"
            ),
        }
        citations = _citations(briefing)
    else:
        pending = copy_records(briefing.get("pending_confirmations"))
        if output_language == "en":
            blocked_text = (
                "Safety conditions or required human confirmations are unresolved; "
                "the assistive action briefing is not released."
            )
            safety_notice = (
                "No operational action is authorized. Real-world execution is prohibited."
            )
        else:
            blocked_text = "当前安全条件或人工确认尚未满足，暂不发布辅助行动简报。"
            safety_notice = "未授权任何执行性行动；系统始终禁止现实世界自动执行。"
        user_visible_response = {
            "display_text": blocked_text,
            "visible_actions": [],
            "visible_blocked_actions": [],
            "pending_confirmations": pending,
            "safety_notice": safety_notice,
        }
        citations = []

    return {
        "stage": "deterministic_final_gate_v2",
        "mode": "fail_closed_deterministic_release",
        "final_status": status,
        "final_response_allowed": allowed,
        "real_world_execution_allowed": False,
        "final_release_threshold": float(final_release_threshold),
        "gate_reason": reason,
        "internal_briefing": briefing,
        "user_visible_response": user_visible_response,
        "visible_actions": copy_records(user_visible_response.get("visible_actions")),
        "citations": citations,
        # Compatibility fields now point only to the safe user-visible view.
        "final_response": user_visible_response,
        "display_text": user_visible_response["display_text"],
    }

