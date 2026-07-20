from __future__ import annotations

import pytest

from fire_agent_demo.runtime.stages.decision.agent_brain.runtime import run_agent_brain_with_mode
from fire_agent_demo.runtime.stages.context.fusion.evidence_registry import build_evidence_registry


@pytest.mark.parametrize(
    ("include_rule", "include_evidence", "include_state"),
    [
        (True, False, False),
        (False, True, False),
        (False, False, True),
        (True, True, True),
    ],
)
def test_selected_4abc_material_enters_agent_brain_decision_context(
    include_rule: bool,
    include_evidence: bool,
    include_state: bool,
) -> None:
    rules = {
        "matches": (
            [
                {
                    "rule_id": "RULE_4A",
                    "title": "Use verified evacuation routes",
                    "text": "Use verified evacuation routes.",
                }
            ]
            if include_rule
            else []
        )
    }
    evidence = {
        "matches": (
            [
                {
                    "chunk_id": "EVIDENCE_4B",
                    "text": "The alternate evacuation route is documented.",
                    "review_status": "reviewed",
                }
            ]
            if include_evidence
            else []
        )
    }
    state = {
        "state_source": "case_snapshot" if include_state else "none",
        "tool_results": (
            {
                "route_status": {
                    "states": [
                        {
                            "state_id": "STATE_4C",
                            "entity_id": "route_a",
                            "status": "open",
                            "review_status": "verified",
                        }
                    ]
                }
            }
            if include_state
            else {}
        ),
    }
    incident = {"incident_type": "fire", "location": "test_site"}
    registry = build_evidence_registry(
        rule_matches=rules,
        evidence_results=evidence,
        tool_results=state,
        incident=incident,
    )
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
    result = run_agent_brain_with_mode(
        {
            "structured_incident": incident,
            "routing_decision": {},
            "rule_matches": rules,
            "evidence_results": evidence,
            "tool_results": state,
        },
        agent_brain_mode="deterministic",
        risk_assessment=risk,
        evidence_registry=registry,
    )
    envelope = result["decision_envelope"]

    assert ("RULE_4A" in envelope["allowed_rule_ids"]) is include_rule
    assert (
        "EVIDENCE_4B" in envelope["allowed_evidence_ids"]
    ) is include_evidence
    assert ("STATE_4C" in envelope["allowed_state_ids"]) is include_state
    assert result["risk_assessment"] == risk
    assert envelope["risk_assessment"] == risk
    assert set(envelope["mandatory_actions"]).issubset(
        {item["action_id"] for item in result["candidate_actions"]}
    )
