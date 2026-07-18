"""Frozen Final Gate v2 behavior retained for one compatibility cycle."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def _records(value: Any) -> list[dict[str, Any]]:
    return [
        deepcopy(item)
        for item in value
        if isinstance(item, dict)
    ] if isinstance(value, list) else []


def apply_final_gate_v2(
    *,
    briefing: dict[str, Any],
    display_text: str,
    risk_assessment: dict[str, Any],
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
    final_release_threshold: float = 0.50,
    output_language: str = "zh-CN",
    **_: Any,
) -> dict[str, Any]:
    """Apply the unchanged legacy v2 release contract."""

    safety_status = str(safety_result.get("status") or "unavailable")
    hitl_status = str(hitl_result.get("status") or "unavailable")
    confidence = risk_assessment.get("confidence_score")
    allowed = bool(
        safety_status in {
            "pass",
            "pass_with_warnings",
            "pass_with_human_confirmation",
        }
        and hitl_status in {
            "human_confirmed",
            "human_confirmation_not_required",
        }
        and isinstance(confidence, (int, float))
        and not isinstance(confidence, bool)
        and float(confidence) >= final_release_threshold
        and str(risk_assessment.get("risk_level") or "").lower()
        not in {"critical", "prohibited_auto", "unknown"}
    )
    if allowed:
        text = display_text
        visible = _records(briefing.get("assistive_actions"))
        blocked = _records(briefing.get("blocked_actions"))
        status = "safety_bounded_briefing_ready"
    else:
        text = (
            "Safety conditions or required human confirmations are unresolved; "
            "the assistive action briefing is not released."
            if output_language == "en"
            else "当前安全条件或人工确认尚未满足，暂不发布辅助行动简报。"
        )
        visible, blocked = [], []
        status = "awaiting_human_confirmation"
    citations = []
    evidence = briefing.get("evidence_basis")
    evidence = evidence if isinstance(evidence, dict) else {}
    if allowed:
        for item in _records(evidence.get("references")):
            source_id = str(item.get("source_id") or "")
            if source_id:
                citations.append(
                    {
                        "citation_id": f"CIT_{source_id}",
                        "evidence_id": source_id,
                        "source_id": source_id,
                        "supports_action_ids": list(
                            item.get("supports_action_ids", [])
                        ),
                        "supports_section": "assistive_or_blocked_actions",
                    }
                )
    user = {
        "display_text": text,
        "visible_actions": visible,
        "visible_blocked_actions": blocked,
        "pending_confirmations": _records(
            briefing.get("pending_confirmations")
        ),
        "safety_notice": (
            "No operational action is authorized. Real-world execution is prohibited."
            if output_language == "en"
            else "未授权任何执行性行动；系统始终禁止现实世界自动执行。"
        ),
    }
    return {
        "stage": "deterministic_final_gate_v2",
        "mode": "legacy_compatibility_fail_closed_release",
        "final_status": status,
        "final_response_allowed": allowed,
        "real_world_execution_allowed": False,
        "final_release_threshold": float(final_release_threshold),
        "gate_reason": "legacy compatibility path",
        "internal_briefing": briefing,
        "user_visible_response": user,
        "visible_actions": visible,
        "citations": citations,
        "final_response": user,
        "display_text": text,
    }


__all__ = ["apply_final_gate_v2"]
