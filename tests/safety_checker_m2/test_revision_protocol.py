from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def test_repair_request_is_bounded_and_routes_to_escp(safe_payload) -> None:
    safe_payload["proof_carrying_supports"][0]["support_status"] = "unsupported"
    safe_payload["escp_decision"]["proof_carrying_supports"][0]["support_status"] = (
        "unsupported"
    )
    result = run_safety_checker(safe_payload)
    repair = result["repair_requests"][0]
    assert result["next_stage"] == "escp_revision"
    assert repair["target_stage"] == "escp_revision"
    assert repair["retry_budget_remaining"] == 1
    assert repair["repair_type"] == "retrieve_evidence"
    assert "Do not create an action" in repair["prohibited_change"]


def test_existing_revision_consumes_budget_without_loop(safe_payload) -> None:
    safe_payload["escp_decision"]["revision_count"] = 1
    safe_payload["proof_carrying_supports"][0]["support_status"] = "unsupported"
    safe_payload["escp_decision"]["proof_carrying_supports"][0]["support_status"] = (
        "unsupported"
    )
    result = run_safety_checker(safe_payload)
    assert result["repair_requests"][0]["retry_budget_remaining"] == 0


def test_plan_level_revision_has_action_bound_repair_request(safe_payload) -> None:
    safe_payload["escp_decision"]["verification_result"]["plan_valid"] = False

    result = run_safety_checker(safe_payload)

    assert result["decision_status"] == "revision_required"
    assert result["next_stage"] == "escp_revision"
    assert result["repair_requests"]
    assert result["repair_requests"][0]["action_id"] == "ACT_VERIFY_ROUTE"
    assert result["repair_requests"][0]["repair_type"] == "reorder_plan"
