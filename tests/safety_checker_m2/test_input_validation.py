from copy import deepcopy

from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def test_service_does_not_mutate_authoritative_input(safe_payload) -> None:
    before = deepcopy(safe_payload)
    result = run_safety_checker(safe_payload)
    assert safe_payload == before
    assert result["decision_status"] == "approved"


def test_legacy_candidates_are_migration_only_fail_closed() -> None:
    payload = {"candidate_actions": [{"action_id": "ACT_LEGACY"}]}
    result = run_safety_checker(payload)
    assert result["decision_status"] == "unavailable_fail_closed"
    assert result["approved_candidate_actions"] == []
    assert result["action_authority_source"] == "legacy_input_adapter_unavailable_fail_closed"


def test_invalid_plan_clears_approval(safe_payload) -> None:
    safe_payload["escp_decision"]["verification_result"]["plan_valid"] = False
    result = run_safety_checker(safe_payload)
    assert result["allowed"] is False
    assert result["approved_candidate_actions"] == []
    assert result["next_stage"] == "escp_revision"
