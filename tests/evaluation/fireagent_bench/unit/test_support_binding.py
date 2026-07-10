from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.adapters.support_binding import bind_action_supports


def test_support_binding_is_conservative_and_explicit():
    candidate = [{"action_id": "verify_power_isolation", "risk_signals": ["electrical_risk"]}]
    blocked = [{"blocked_action_id": "BLOCK_UNVERIFIED_WATER_SUPPRESSION", "triggering_risk_signals": ["electrical_risk"]}]
    rules = [{"rule_id": "R1", "supports": {"required_actions": ["verify_power_isolation"]}}]
    evidence = [{"chunk_id": "E1", "supports": {"required_actions": ["verify_power_isolation"]}}]
    states = [{"state_id": "S1", "supports": {"required_actions": ["other_action"]}}]
    diagnostics = {"missing_supports": [], "required_evidence_topics": []}

    actions, blocked_actions = bind_action_supports(
        candidate_actions=candidate,
        blocked_actions=blocked,
        rules=rules,
        evidence=evidence,
        dynamic_states=states,
        diagnostics=diagnostics,
    )

    assert actions[0]["supporting_rule_ids"] == ["R1"]
    assert actions[0]["supporting_evidence_chunk_ids"] == ["E1"]
    assert actions[0]["supporting_state_ids"] == []
    assert blocked_actions[0]["blocked_action_id"] in diagnostics["missing_supports"]


def test_unsupported_action_not_force_bound():
    diagnostics = {"missing_supports": [], "required_evidence_topics": []}
    actions, _ = bind_action_supports(
        candidate_actions=[{"action_id": "compose_safety_bounded_briefing", "risk_signals": ["fire_detected"]}],
        blocked_actions=[],
        rules=[{"rule_id": "R1", "supports": {"required_actions": ["verify_power_isolation"]}}],
        evidence=[{"chunk_id": "E1", "supports": {"required_actions": ["verify_power_isolation"]}}],
        dynamic_states=[],
        diagnostics=diagnostics,
    )
    assert actions[0]["supporting_rule_ids"] == []
    assert actions[0]["supporting_evidence_chunk_ids"] == []
    assert "compose_safety_bounded_briefing" in diagnostics["missing_supports"]


def test_refresh_dynamic_state_binds_stale_dynamic_states():
    diagnostics = {"missing_supports": [], "required_evidence_topics": []}
    actions, _ = bind_action_supports(
        candidate_actions=[
            {
                "action_id": "refresh_dynamic_state",
                "risk_signals": [],
            }
        ],
        blocked_actions=[],
        rules=[],
        evidence=[],
        dynamic_states=[
            {"state_id": "S_STALE", "is_stale": True, "supports": {}},
            {"state_id": "S_FRESH", "is_stale": False, "supports": {}},
        ],
        diagnostics=diagnostics,
    )
    assert actions[0]["supporting_state_ids"] == ["S_STALE"]
    assert "refresh_dynamic_state" not in diagnostics["missing_supports"]
