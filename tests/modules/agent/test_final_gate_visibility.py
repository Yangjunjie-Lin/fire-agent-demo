from __future__ import annotations

from fire_agent_demo.composition.final_gate import apply_final_gate


BRIEFING = {
    "stage": "deterministic_structured_briefing_v1",
    "assistive_actions": [
        {"action_id": "ACT_RESCUE_PREPARE", "title": "SECRET ACTION TITLE"}
    ],
    "blocked_actions": [
        {"blocked_action_id": "BLOCK_REAL_WORLD_EXECUTION", "title": "No execution"}
    ],
    "pending_confirmations": [
        {
            "confirmation_id": "CONFIRM_POWER_ISOLATION",
            "question": "Is power isolated?",
        }
    ],
    "evidence_basis": {
        "references": [
            {
                "source_id": "RULE_1",
                "supports_action_ids": ["ACT_RESCUE_PREPARE"],
            }
        ]
    },
}


def _gate(*, confirmed: bool) -> dict:
    return apply_final_gate(
        briefing=BRIEFING,
        display_text="SECRET ACTION TITLE\nfull briefing",
        canonical_input={"degradation_requirements": {}},
        routing_plan={"degraded_mode": {}},
        risk_assessment={"risk_level": "medium", "confidence_score": 0.9},
        safety_result={"status": "pass_with_human_confirmation"},
        hitl_result={
            "status": "human_confirmed" if confirmed else "awaiting_human_confirmation",
            "confirmation_tasks": [] if confirmed else BRIEFING["pending_confirmations"],
        },
        output_language="en",
    )


def test_blocked_gate_hides_assistive_actions_and_titles() -> None:
    result = _gate(confirmed=False)
    assert result["stage"] == "deterministic_final_gate_v2"
    assert result["final_response_allowed"] is False
    assert result["user_visible_response"]["visible_actions"] == []
    assert "SECRET ACTION TITLE" not in result["display_text"]
    assert result["citations"] == []


def test_blocked_gate_preserves_audit_only_internal_briefing() -> None:
    result = _gate(confirmed=False)
    assert result["internal_briefing"] == BRIEFING
    assert result["final_response"] == result["user_visible_response"]
    assert result["user_visible_response"]["pending_confirmations"]


def test_allowed_gate_exposes_only_approved_briefing_actions() -> None:
    result = _gate(confirmed=True)
    assert result["final_response_allowed"] is True
    assert result["user_visible_response"]["visible_actions"] == BRIEFING[
        "assistive_actions"
    ]
    assert result["user_visible_response"]["visible_blocked_actions"] == BRIEFING[
        "blocked_actions"
    ]
    assert result["citations"][0]["evidence_id"] == "RULE_1"
