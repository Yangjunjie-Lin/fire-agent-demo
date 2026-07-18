from __future__ import annotations

from copy import deepcopy

from fire_agent_demo.runtime.contracts.stage_contracts import validate_escp_stage_contract


def _valid_result() -> dict:
    action = {"action_id": "ACT_SAFE"}
    plan = {
        "plan_id": "PLAN_SAFE",
        "ordered_action_ids": ["ACT_SAFE"],
    }
    support = {"action_id": "ACT_SAFE", "support_status": "verified"}
    escp = {
        "schema_version": "escp-agent-decision-v1",
        "candidate_plans": [plan],
        "selected_plan_id": "PLAN_SAFE",
        "selected_actions": [action],
        "proof_carrying_supports": [support],
        "verification_result": {"plan_valid": True},
        "retrieval_policy": {"retrieval_level": "R0", "llm_controlled": False},
        "real_world_execution_allowed": False,
        "next_stage": "safety_checker",
    }
    return {
        "agent_output": {
            "next_stage": "escp",
            "decision_context_source": "rule_evidence_state_fusion",
            "planning_authority": "escp",
            "action_catalog": [action],
            "candidate_actions": [action],
            "escp_selected_actions": [action],
            "requires_human_confirmation": False,
        },
        "escp_result": escp,
        "safety_result": {
            "action_authority_source": "escp_verified_selected_actions",
            "approved_candidate_actions": [action],
        },
        "deterministic_final_response": {"final_response_allowed": True},
    }


def test_valid_escp_stage_contract_is_accepted() -> None:
    assert validate_escp_stage_contract(_valid_result()) == ()


def test_duplicate_candidate_plan_ids_are_rejected() -> None:
    broken = deepcopy(_valid_result())
    broken["escp_result"]["candidate_plans"].append(
        deepcopy(broken["escp_result"]["candidate_plans"][0])
    )

    errors = validate_escp_stage_contract(broken)

    assert "ESCP candidate plan IDs are not unique" in errors
