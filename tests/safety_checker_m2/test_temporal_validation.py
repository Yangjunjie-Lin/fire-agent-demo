from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def test_fresh_state_is_approved(state_payload) -> None:
    result = run_safety_checker(
        state_payload, evaluation_time="2026-07-18T12:00:00+08:00"
    )
    assert result["decision_status"] == "approved"
    assert result["action_decisions"][0]["freshness_status"] == "fresh"


def test_stale_state_requires_refresh_revision(state_payload) -> None:
    state_payload["evidence_registry"]["states"][0]["observed_at"] = (
        "2026-07-18T11:00:00+08:00"
    )
    result = run_safety_checker(
        state_payload, evaluation_time="2026-07-18T12:00:00+08:00"
    )
    assert result["decision_status"] == "revision_required"
    assert result["action_decisions"][0]["freshness_status"] == "stale"
    assert result["repair_requests"][0]["repair_type"] == "refresh_state"


def test_future_or_timezone_free_timestamp_never_approves_critical_state(state_payload) -> None:
    for field in ("candidate_actions", "escp_selected_actions", "action_catalog"):
        state_payload[field][0]["critical"] = True
        state_payload[field][0]["severity"] = "critical"
    state_payload["escp_decision"]["selected_actions"][0]["critical"] = True
    state_payload["escp_decision"]["selected_actions"][0]["severity"] = "critical"
    state_payload["decision_envelope"]["mandatory_actions"] = ["ACT_VERIFY_ROUTE"]
    for observed_at in ("2026-07-18T13:00:00+08:00", "2026-07-18T11:59:30"):
        state_payload["evidence_registry"]["states"][0]["observed_at"] = observed_at
        result = run_safety_checker(
            state_payload, evaluation_time="2026-07-18T12:00:00+08:00"
        )
        assert result["decision_status"] == "unavailable_fail_closed"
        assert result["approved_candidate_actions"] == []
