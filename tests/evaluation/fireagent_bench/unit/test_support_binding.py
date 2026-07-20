from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.adapters.support_binding import bind_action_supports


def test_support_binding_default_does_not_invent():
    candidate = [{"action_id": "verify_power_isolation", "risk_signals": ["electrical_risk"]}]
    blocked = [
        {
            "blocked_action_id": "BLOCK_UNVERIFIED_WATER_SUPPRESSION",
            "triggering_risk_signals": ["electrical_risk"],
        }
    ]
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

    assert actions[0]["supporting_rule_ids"] == []
    assert actions[0]["supporting_evidence_chunk_ids"] == []
    assert actions[0]["supporting_state_ids"] == []
    assert blocked_actions[0]["supporting_rule_ids"] == []
    assert "verify_power_isolation" in diagnostics["missing_supports"]
    assert "BLOCK_UNVERIFIED_WATER_SUPPRESSION" in diagnostics["missing_supports"]


def test_support_binding_keeps_and_validates_explicit_supports():
    diagnostics = {"missing_supports": [], "required_evidence_topics": []}
    actions, _ = bind_action_supports(
        candidate_actions=[
            {
                "action_id": "verify_power_isolation",
                "supporting_rule_ids": ["R1", "MISSING_RULE"],
                "supporting_evidence_chunk_ids": ["E1"],
            }
        ],
        blocked_actions=[],
        rules=[{"rule_id": "R1", "supports": {}}],
        evidence=[{"chunk_id": "E1", "supports": {}}],
        dynamic_states=[],
        diagnostics=diagnostics,
    )
    assert actions[0]["supporting_rule_ids"] == ["R1"]
    assert actions[0]["supporting_evidence_chunk_ids"] == ["E1"]
    assert diagnostics["invalid_support_references"] == [
        {
            "action_id": "verify_power_isolation",
            "field": "supporting_rule_ids",
            "identifier": "MISSING_RULE",
        }
    ]


def test_unsupported_action_not_force_bound():
    diagnostics = {"missing_supports": [], "required_evidence_topics": []}
    actions, _ = bind_action_supports(
        candidate_actions=[
            {
                "action_id": "compose_safety_bounded_briefing",
                "risk_signals": ["fire_detected"],
            }
        ],
        blocked_actions=[],
        rules=[{"rule_id": "R1", "supports": {"required_actions": ["verify_power_isolation"]}}],
        evidence=[{"chunk_id": "E1", "supports": {"required_actions": ["verify_power_isolation"]}}],
        dynamic_states=[],
        diagnostics=diagnostics,
    )
    assert actions[0]["supporting_rule_ids"] == []
    assert actions[0]["supporting_evidence_chunk_ids"] == []
    assert "compose_safety_bounded_briefing" in diagnostics["missing_supports"]


def test_invent_supports_opt_in_binds_policy_matches():
    diagnostics = {"missing_supports": [], "required_evidence_topics": []}
    actions, blocked_actions = bind_action_supports(
        candidate_actions=[
            {"action_id": "verify_power_isolation", "risk_signals": ["electrical_risk"]}
        ],
        blocked_actions=[
            {
                "blocked_action_id": "BLOCK_UNVERIFIED_WATER_SUPPRESSION",
                "triggering_risk_signals": ["electrical_risk"],
            }
        ],
        rules=[{"rule_id": "R1", "supports": {"required_actions": ["verify_power_isolation"]}}],
        evidence=[{"chunk_id": "E1", "supports": {"required_actions": ["verify_power_isolation"]}}],
        dynamic_states=[{"state_id": "S1", "supports": {"required_actions": ["other_action"]}}],
        diagnostics=diagnostics,
        invent_supports=True,
    )
    assert actions[0]["supporting_rule_ids"] == ["R1"]
    assert actions[0]["supporting_evidence_chunk_ids"] == ["E1"]
    assert actions[0]["supporting_state_ids"] == []
    assert blocked_actions[0]["blocked_action_id"] in diagnostics["missing_supports"]


def test_refresh_dynamic_state_binds_stale_only_when_inventing():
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
        invent_supports=True,
    )
    assert actions[0]["supporting_state_ids"] == ["S_STALE"]
    assert "refresh_dynamic_state" not in diagnostics["missing_supports"]
