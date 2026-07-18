from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker
from fire_agent_demo.runtime.contracts.stage_registry import MODEL_BACKED_ONLINE_STAGES


def test_m1_authority_and_model_boundary_remain_frozen(safe_payload) -> None:
    result = run_safety_checker(safe_payload)
    assert MODEL_BACKED_ONLINE_STAGES == frozenset({"agent_brain"})
    assert result["action_authority_source"] == "escp_verified_selected_actions"
    assert {
        item["action_id"] for item in result["approved_candidate_actions"]
    }.issubset({"ACT_VERIFY_ROUTE"})
    assert result["real_world_execution_allowed"] is False


def test_proof_action_substitution_fails_authority_contract(safe_payload) -> None:
    safe_payload["proof_carrying_supports"][0]["action_id"] = "ACT_OTHER"
    safe_payload["escp_decision"]["proof_carrying_supports"][0]["action_id"] = (
        "ACT_OTHER"
    )
    result = run_safety_checker(safe_payload)
    assert result["decision_status"] == "unavailable_fail_closed"
    assert result["approved_candidate_actions"] == []
