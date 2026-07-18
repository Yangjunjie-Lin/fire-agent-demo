from __future__ import annotations

from fire_agent_demo.runtime.stages.output.composer import (
    build_structured_briefing,
    render_briefing,
)
from fire_agent_demo.runtime.stages.output.final_gate import apply_final_gate
from fire_agent_demo.runtime.stages.input import canonicalize_input


def _routing_plan() -> dict:
    return {
        "stage": "safe_router_v2",
        "selected_tools": [
            {"tool_id": "4A_rule_filter", "required": True, "status": "required"},
            {"tool_id": "4B_evidence_grounding", "required": True, "status": "required"},
        ],
        "routing_decisions": [
            {"decision_id": "D1", "decision": "4A_rule_filter_required"},
        ],
        "deferred_tools": [],
        "degraded_mode": {"status": "normal", "soft_release_prohibited": False},
    }


def _briefing() -> dict:
    return build_structured_briefing(
        canonical_input=canonicalize_input("Warehouse fire reported at Bay 3."),
        routing_plan=_routing_plan(),
        agent_output={
            "situation_summary": {"risk_level": "medium"},
            "evidence_used": {"top_rules": [], "top_evidence": []},
            "dynamic_state_used": {},
        },
        safety_result={
            "status": "pass",
            "approved_candidate_actions": [
                {
                    "action_id": "ACT_KEEP",
                    "title": "Verify the reported condition",
                    "supporting_rule_ids": ["RULE_KEEP"],
                }
            ],
            "blocked_actions_enforced": [
                {
                    "blocked_action_id": "BLOCK_KEEP",
                    "reason": "Automatic field actuation is prohibited",
                }
            ],
            "required_confirmations": [],
        },
        hitl_result={
            "status": "human_confirmation_not_required",
            "confirmation_tasks": [],
        },
    )


def test_composer_exposes_router_context_without_misnaming_it_supervisor() -> None:
    briefing = _briefing()

    assert briefing["routing_context"]["stage"] == "safe_router_v2"
    assert briefing["routing_context"]["selected_tools"][0]["tool_id"] == "4A_rule_filter"
    assert "supervisor" not in briefing
    assert briefing["safety_boundary"]["real_world_execution_allowed"] is False


def test_final_gate_preserves_deterministic_briefing_and_ids() -> None:
    briefing = _briefing()
    display_text = render_briefing(briefing, language="en")
    final = apply_final_gate(
        briefing=briefing,
        display_text=display_text,
        canonical_input={"degradation_requirements": {"soft_release_prohibited": False}},
        routing_plan=_routing_plan(),
        risk_assessment={"risk_level": "medium", "confidence_score": 0.9},
        safety_result={"status": "pass"},
        hitl_result={
            "status": "human_confirmation_not_required",
            "confirmation_tasks": [],
        },
    )

    assert final["stage"] == "deterministic_final_gate_v2"
    assert final["final_response_allowed"] is True
    assert final["real_world_execution_allowed"] is False
    assert "ACT_KEEP" in final["display_text"]
    assert "BLOCK_KEEP" in final["display_text"]
    assert final["internal_briefing"] == briefing
    assert final["final_response"] == final["user_visible_response"]
    assert final["user_visible_response"]["visible_actions"] == briefing[
        "assistive_actions"
    ]
