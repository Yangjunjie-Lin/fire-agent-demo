from __future__ import annotations

from fire_agent_demo.runtime.stages.decision.escp.merger import merge_escp_result
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker
from fire_agent_demo.runtime.contracts.stage_contracts import validate_escp_stage_contract


def test_safety_approval_cannot_exceed_escp_selected_actions() -> None:
    selected = {
        "action_id": "ACT_SAFE",
        "title": "Safe action",
        "action_type": "verification",
        "supporting_rule_ids": [],
        "supporting_evidence_chunk_ids": [],
        "supporting_state_ids": [],
        "requires_human_confirmation": False,
    }
    upstream = {
        **selected,
        "action_id": "ACT_UPSTREAM_ONLY",
        "title": "Upstream only",
    }
    escp = {
        "schema_version": "escp-agent-decision-v1",
        "candidate_plans": [
            {"plan_id": "PLAN_SAFE", "ordered_action_ids": ["ACT_SAFE"]}
        ],
        "selected_plan_id": "PLAN_SAFE",
        "selected_actions": [selected],
        "proof_carrying_supports": [
            {
                "action_id": "ACT_SAFE",
                "support_status": "verified",
                "support_score": 1.0,
            }
        ],
        "verification_result": {"plan_valid": True},
        "retrieval_policy": {"retrieval_level": "R0", "llm_controlled": False},
        "real_world_execution_allowed": False,
        "next_stage": "safety_checker",
    }
    merged = merge_escp_result(
        {
            "next_stage": "escp",
            "decision_context_source": "rule_evidence_state_fusion",
            "planning_authority": "escp",
            "candidate_actions": [selected, upstream],
            "action_catalog": [selected, upstream],
            "blocked_actions": [],
            "missing_confirmations": [],
            "requires_human_confirmation": False,
            "risk_assessment": {
                "risk_level": "low",
                "confidence_score": 1.0,
                "risk_severity_score": 0.0,
            },
            "situation_summary": {
                "risk_level": "low",
                "fire_detected": False,
                "blocked_routes": [],
            },
            "dynamic_state_used": {},
            "decision_envelope": {
                "mandatory_actions": [],
                "mandatory_blocked_actions": [],
            },
        },
        escp,
    )
    safety = run_safety_checker(merged)
    result = {
        "agent_output": merged,
        "escp_result": escp,
        "safety_result": safety,
        "deterministic_final_response": {"final_response_allowed": True},
    }

    assert {
        item["action_id"] for item in safety["approved_candidate_actions"]
    }.issubset({"ACT_SAFE"})
    assert validate_escp_stage_contract(result) == ()
