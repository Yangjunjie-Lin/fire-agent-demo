from fire_agent_demo.runtime.stages.safety.checker import SafetyChecker, run_safety_checker


def test_facade_and_legacy_fields_remain_available(safe_payload) -> None:
    function_result = run_safety_checker(safe_payload)
    class_result = SafetyChecker().check(safe_payload)
    assert function_result == class_result
    for field in (
        "status",
        "allowed",
        "approved_candidate_actions",
        "actions_requiring_revision",
        "blocked_actions_enforced",
        "required_confirmations",
        "requires_human_confirmation",
        "action_authority_source",
        "real_world_execution_allowed",
        "next_stage",
    ):
        assert field in function_result


def test_old_status_mapping_is_not_canonical_authority(safe_payload) -> None:
    result = run_safety_checker(safe_payload)
    assert result["decision_status"] == "approved"
    assert result["status"] == "pass"
    assert result["schema_version"] == "safety-decision-v2"
