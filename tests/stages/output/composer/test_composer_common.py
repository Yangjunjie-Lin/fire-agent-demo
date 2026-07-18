from __future__ import annotations

from fire_agent_demo.runtime.stages.output.composer import build_structured_briefing, render_briefing


def _briefing() -> dict:
    return build_structured_briefing(
        canonical_input={"raw_input": "x", "normalized_text": "x"},
        routing_plan={
            "stage": "safe_router_v2",
            "selected_tools": [],
            "routing_decisions": [],
            "deferred_tools": [],
            "degraded_mode": {"status": "normal"},
        },
        agent_output={
            "situation_summary": {"risk_level": "high"},
            "evidence_used": {},
            "dynamic_state_used": {},
        },
        safety_result={
            "status": "pass_with_human_confirmation",
            "approved_candidate_actions": [
                {
                    "action_id": "ACT_KEEP_EXACT",
                    "title": "Check state",
                    "supporting_rule_ids": ["RULE_KEEP_EXACT"],
                }
            ],
            "blocked_actions_enforced": [
                {
                    "blocked_action_id": "BLOCK_KEEP_EXACT",
                    "reason": "unsafe",
                }
            ],
        },
        hitl_result={
            "status": "awaiting_human_confirmation",
            "confirmation_tasks": [
                {
                    "confirmation_id": "CONFIRM_KEEP_EXACT",
                    "status": "pending",
                    "question": "Confirm?",
                }
            ],
        },
    )


def test_composer_is_deterministic_and_preserves_ids() -> None:
    first = _briefing()
    second = _briefing()
    assert first == second
    assert first["assistive_actions"][0]["action_id"] == "ACT_KEEP_EXACT"
    assert first["blocked_actions"][0]["blocked_action_id"] == "BLOCK_KEEP_EXACT"
    assert first["pending_confirmations"][0]["confirmation_id"] == "CONFIRM_KEEP_EXACT"
    assert first["evidence_basis"]["references"][0]["source_id"] == "RULE_KEEP_EXACT"


def test_bilingual_templates_are_deterministic() -> None:
    briefing = _briefing()
    zh = render_briefing(briefing, language="zh-CN")
    en = render_briefing(briefing, language="en")
    assert zh == render_briefing(briefing, language="zh-CN")
    assert "辅助行动" in zh
    assert "Assistive Actions" in en
    for identifier in (
        "ACT_KEEP_EXACT",
        "BLOCK_KEEP_EXACT",
        "CONFIRM_KEEP_EXACT",
        "RULE_KEEP_EXACT",
    ):
        assert identifier in zh
        assert identifier in en

