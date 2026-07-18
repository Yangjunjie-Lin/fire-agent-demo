from __future__ import annotations

from fire_agent_demo.runtime.stages.output.composer import build_structured_briefing, render_briefing


def _briefing() -> dict:
    return build_structured_briefing(
        canonical_input={"raw_input": "x", "normalized_text": "x"},
        routing_plan={"stage": "safe_router_v2"},
        agent_output={
            "situation_summary": {"risk_level": "high", "scenario_type": "fire"},
            "evidence_used": {},
            "dynamic_state_used": {},
            "evidence_gaps": [
                {"topic": "occupancy_status", "reason": "MODEL FREE TEXT"}
            ],
        },
        safety_result={
            "status": "pass_with_human_confirmation",
            "approved_candidate_actions": [
                {
                    "action_id": "ACT_ELECTRICAL_POWER_CHECK",
                    "title": "UNTRUSTED FREE TITLE",
                    "supporting_rule_ids": ["RULE_1"],
                }
            ],
            "blocked_actions_enforced": [
                {
                    "blocked_action_id": "BLOCK_REAL_WORLD_EXECUTION",
                    "title": "UNTRUSTED BLOCK TITLE",
                }
            ],
            "required_confirmations": [
                {
                    "confirmation_id": "CONFIRM_POWER_ISOLATION",
                    "question": "UNTRUSTED QUESTION",
                }
            ],
        },
        hitl_result={"confirmation_tasks": []},
    )


def test_chinese_deterministic_template_preserves_identifiers() -> None:
    text = render_briefing(_briefing(), language="zh-CN")
    assert "风险等级" in text
    assert "[ACT_ELECTRICAL_POWER_CHECK] 核验电源隔离条件" in text
    assert "[BLOCK_REAL_WORLD_EXECUTION]" in text
    assert "[CONFIRM_POWER_ISOLATION]" in text
    assert "[RULE_1]" in text
    assert "real_world_execution_allowed: false" in text


def test_english_deterministic_template_does_not_render_free_model_facts() -> None:
    text = render_briefing(_briefing(), language="en")
    assert "Risk Level" in text
    assert "Verify power-isolation conditions" in text
    assert "UNTRUSTED FREE TITLE" not in text
    assert "MODEL FREE TEXT" not in text
    assert "UNTRUSTED QUESTION" not in text
    assert "[occupancy_status] evidence_gap" in text
