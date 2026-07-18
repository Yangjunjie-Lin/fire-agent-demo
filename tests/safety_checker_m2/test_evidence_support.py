from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def _set_status(payload, status: str) -> None:
    payload["proof_carrying_supports"][0]["support_status"] = status
    payload["escp_decision"]["proof_carrying_supports"][0]["support_status"] = status


def test_contradicted_critical_proof_is_hard_blocked(state_payload) -> None:
    for field in ("candidate_actions", "escp_selected_actions", "action_catalog"):
        state_payload[field][0]["critical"] = True
        state_payload[field][0]["severity"] = "critical"
    state_payload["escp_decision"]["selected_actions"][0]["critical"] = True
    state_payload["escp_decision"]["selected_actions"][0]["severity"] = "critical"
    state_payload["decision_envelope"]["mandatory_actions"] = ["ACT_VERIFY_ROUTE"]
    _set_status(state_payload, "contradicted")
    result = run_safety_checker(state_payload, evaluation_time="2026-07-18T12:00:00+08:00")
    assert result["action_decisions"][0]["decision"] == "blocked"
    assert result["approved_candidate_actions"] == []


def test_partial_noncritical_support_requires_confirmation(safe_payload) -> None:
    _set_status(safe_payload, "partial")
    result = run_safety_checker(safe_payload)
    assert result["decision_status"] == "approved_with_confirmation"
    assert result["conditionally_approved_actions"][0]["action_id"] == "ACT_VERIFY_ROUTE"


def test_evidence_chunk_id_is_a_registered_support_identifier(safe_payload) -> None:
    valid_payload = safe_payload
    for action in (
        valid_payload["candidate_actions"][0],
        valid_payload["escp_selected_actions"][0],
        valid_payload["action_catalog"][0],
        valid_payload["escp_decision"]["selected_actions"][0],
    ):
        action["supporting_evidence_chunk_ids"] = ["CHUNK_ROUTE_1"]
    valid_payload["proof_carrying_supports"][0]["evidence_chunk_ids"] = [
        "CHUNK_ROUTE_1"
    ]
    valid_payload["escp_decision"]["proof_carrying_supports"][0][
        "evidence_chunk_ids"
    ] = ["CHUNK_ROUTE_1"]
    valid_payload["evidence_registry"]["evidence"] = [
        {"chunk_id": "CHUNK_ROUTE_1", "supports": ["ACT_VERIFY_ROUTE"]}
    ]
    valid_payload["evidence_registry"]["evidence_ids"] = ["CHUNK_ROUTE_1"]

    result = run_safety_checker(valid_payload)

    assert result["decision_status"] == "approved"
    assert result["action_decisions"][0]["supporting_evidence_ids"] == [
        "CHUNK_ROUTE_1"
    ]
