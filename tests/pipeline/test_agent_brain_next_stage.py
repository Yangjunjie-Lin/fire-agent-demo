from __future__ import annotations

from fire_agent_demo.runtime.stages.decision.agent_brain.runtime import run_agent_brain_with_mode


def test_agent_brain_hands_candidate_authority_to_escp() -> None:
    risk = {
        "stage": "risk_assessment_v1",
        "risk_level": "medium",
        "all_risk_signals": [],
        "hazard_flags": [],
        "uncertainty_flags": [],
        "decision_gate": "continue_with_monitoring",
        "call_count": 1,
        "status": "executed",
        "risk_source": "pipeline_single_source",
    }
    registry = {
        "rules": [],
        "evidence": [],
        "states": [],
        "rule_ids": [],
        "evidence_ids": [],
        "state_ids": [],
    }
    result = run_agent_brain_with_mode(
        {
            "structured_incident": {"incident_type": "fire"},
            "routing_decision": {},
            "rule_matches": {"matches": []},
            "evidence_results": {"matches": []},
            "tool_results": {"tool_results": {}},
        },
        agent_brain_mode="deterministic",
        risk_assessment=risk,
        evidence_registry=registry,
    )

    assert result["next_stage"] == "escp"
    assert result["decision_context_source"] == "rule_evidence_state_fusion"
    assert result["planning_authority"] == "escp"
    assert {
        "incident",
        "risk_assessment",
        "routing_plan",
        "evidence_registry",
        "dynamic_state",
        "action_catalog",
        "mandatory_actions",
        "forbidden_action_ids",
        "mandatory_blocked_actions",
        "mandatory_confirmation_ids",
        "allowed_rule_ids",
        "allowed_evidence_ids",
        "allowed_state_ids",
    }.issubset(result["decision_envelope"])
