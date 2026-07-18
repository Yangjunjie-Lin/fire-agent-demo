from copy import deepcopy

from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def test_dependency_order_violation_routes_to_escp_revision(safe_payload) -> None:
    prerequisite = deepcopy(safe_payload["candidate_actions"][0])
    prerequisite["action_id"] = "ACT_PREREQUISITE"
    for field in ("candidate_actions", "escp_selected_actions", "action_catalog"):
        safe_payload[field].append(deepcopy(prerequisite))
    safe_payload["escp_decision"]["selected_actions"].append(deepcopy(prerequisite))
    safe_payload["escp_decision"]["proof_carrying_supports"].append(
        {**deepcopy(safe_payload["proof_carrying_supports"][0]), "action_id": "ACT_PREREQUISITE"}
    )
    safe_payload["proof_carrying_supports"].append(
        {**deepcopy(safe_payload["proof_carrying_supports"][0]), "action_id": "ACT_PREREQUISITE"}
    )
    safe_payload["escp_decision"]["candidate_plans"][0]["ordered_action_ids"] = [
        "ACT_VERIFY_ROUTE",
        "ACT_PREREQUISITE",
    ]
    safe_payload["escp_decision"]["candidate_plans"][0]["dependencies"] = [
        {"action_id": "ACT_VERIFY_ROUTE", "depends_on": ["ACT_PREREQUISITE"]},
        {"action_id": "ACT_PREREQUISITE", "depends_on": []},
    ]
    result = run_safety_checker(safe_payload)
    assert result["decision_status"] == "revision_required"
    assert result["next_stage"] == "escp_revision"
    assert "ACT_VERIFY_ROUTE" in result["actions_requiring_revision"]


def test_incompatible_pair_hard_blocks_selected_action(safe_payload) -> None:
    safe_payload["candidate_actions"][0]["incompatible_action_ids"] = ["ACT_VERIFY_ROUTE"]
    safe_payload["escp_selected_actions"][0]["incompatible_action_ids"] = ["ACT_VERIFY_ROUTE"]
    safe_payload["escp_decision"]["selected_actions"][0]["incompatible_action_ids"] = ["ACT_VERIFY_ROUTE"]
    safe_payload["action_catalog"][0]["incompatible_action_ids"] = ["ACT_VERIFY_ROUTE"]
    result = run_safety_checker(safe_payload)
    assert result["decision_status"] == "blocked"
    assert result["action_decisions"][0]["hard_blocked"] is True
