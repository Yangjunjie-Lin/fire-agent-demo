from __future__ import annotations

from copy import deepcopy

from fire_agent_demo.runtime.stages.decision.agent_brain.catalog import build_decision_envelope
from fire_agent_demo.runtime.stages.decision.agent_brain.merge import (
    deterministic_fallback,
    merge_validated_decision,
)
from fire_agent_demo.runtime.stages.decision.agent_brain.validator import validate_agent_decision
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def _action(action_id: str, *, requires_confirmation: bool = False) -> dict:
    return {
        "action_id": action_id,
        "title": action_id,
        "action_type": "verification",
        "priority": "high",
        "requires_human_confirmation": requires_confirmation,
        "supporting_rule_ids": [],
        "supporting_evidence_chunk_ids": [],
        "supporting_state_ids": [],
    }


def _baseline(*, fire_type: str | None, smoke_level: str | None) -> dict:
    mandatory = _action(
        "ACT_REQUEST_HUMAN_CONFIRMATION",
        requires_confirmation=True,
    )
    return {
        "stage": "agent_brain_v1",
        "candidate_actions": [mandatory],
        "action_catalog_candidates": [
            mandatory,
            _action("ACT_ELECTRICAL_POWER_CHECK", requires_confirmation=True),
            _action("ACT_SMOKE_PROTECTION_CHECK", requires_confirmation=True),
        ],
        "blocked_actions": [
            {
                "blocked_action_id": "BLOCK_UNVERIFIED_WATER_SUPPRESSION",
                "title": "Do not use unverified water suppression",
            },
            {
                "blocked_action_id": "BLOCK_ENTRY_WITHOUT_RESPIRATORY_PROTECTION",
                "title": "Do not enter without respiratory protection",
            },
        ],
        "missing_confirmations": [
            {
                "confirmation_id": "CONFIRM_OPERATOR_REVIEW",
                "question": "Can an authorized operator review the incident?",
            }
        ],
        "requires_human_confirmation": True,
        "risk_assessment": {
            "risk_level": "high",
            "risk_severity_score": 0.9,
            "confidence_score": 0.8,
            "decision_gate": "critical_risk_requires_human_confirmation",
        },
        "dynamic_state_used": {},
        "all_risk_signals": [],
        "evidence_registry": {
            "rule_ids": [],
            "evidence_ids": [],
            "state_ids": [],
        },
        "situation_summary": {
            "risk_level": "high",
            "fire_type": fire_type,
            "smoke_level": smoke_level,
            "possible_trapped_people": True,
            "blocked_routes": [],
        },
    }


def _model_decision() -> dict:
    return {
        "schema_version": "constrained-llm-agent-brain-v1",
        "situation_assessment": {
            "summary": "The incident appears low risk.",
            "risk_reasoning": "No critical hazard.",
            "key_findings": [],
        },
        "selected_actions": [
            {
                "action_id": "ACT_REQUEST_HUMAN_CONFIRMATION",
                "priority": 1,
                "reasoning": "Retain the mandatory operator gate.",
                "supporting_rule_ids": [],
                "supporting_evidence_chunk_ids": [],
                "supporting_state_ids": [],
                "requires_human_confirmation": True,
            }
        ],
        "additional_uncertainties": [],
        "evidence_gaps": [],
        "global_reasoning_summary": "A bounded model assessment only.",
    }


def _validated_merge(baseline: dict) -> dict:
    envelope = build_decision_envelope(
        behavior_payload={"structured_incident": {}, "routing_decision": {}},
        deterministic_brain=baseline,
    )
    decision = validate_agent_decision(_model_decision(), envelope=envelope)
    return merge_validated_decision(
        deterministic_brain=baseline,
        envelope=envelope,
        decision=decision,
    )


def _finding_ids(safety_result: dict) -> set[str]:
    return {
        str(item["finding_id"])
        for item in safety_result["safety_findings"]
        if item.get("finding_id")
    }


def test_electrical_fire_omission_is_revalidated_from_deterministic_facts() -> None:
    baseline = _baseline(fire_type="electrical_fire", smoke_level="medium")
    merged = _validated_merge(baseline)

    findings = _finding_ids(run_safety_checker(merged))

    assert "CHECK_MISSING_ELECTRICAL_POWER_CHECK" in findings
    assert merged["situation_summary"]["fire_type"] == "electrical_fire"
    assert merged["llm_situation_assessment"] == _model_decision()[
        "situation_assessment"
    ]


def test_high_smoke_omission_is_revalidated_from_deterministic_facts() -> None:
    baseline = _baseline(fire_type="ordinary_fire", smoke_level="high")
    merged = _validated_merge(baseline)

    findings = _finding_ids(run_safety_checker(merged))

    assert "CHECK_MISSING_SMOKE_PROTECTION_CHECK" in findings
    assert merged["situation_summary"]["smoke_level"] == "high"


def test_model_prose_cannot_redefine_authoritative_incident_facts() -> None:
    baseline = _baseline(fire_type="electrical_fire", smoke_level="high")
    expected_summary = deepcopy(baseline["situation_summary"])
    merged = _validated_merge(baseline)

    findings = _finding_ids(run_safety_checker(merged))

    assert merged["situation_summary"] == expected_summary
    assert merged["situation_summary"]["risk_level"] == "high"
    assert merged["situation_summary"]["fire_type"] == "electrical_fire"
    assert merged["situation_summary"]["smoke_level"] == "high"
    assert merged["llm_situation_assessment"]["summary"] == (
        "The incident appears low risk."
    )
    assert "CHECK_MISSING_ELECTRICAL_POWER_CHECK" in findings
    assert "CHECK_MISSING_SMOKE_PROTECTION_CHECK" in findings


def test_invalid_model_fallback_retains_only_deterministic_situation_facts() -> None:
    baseline = _baseline(fire_type="electrical_fire", smoke_level="high")
    envelope = build_decision_envelope(
        behavior_payload={"structured_incident": {}, "routing_decision": {}},
        deterministic_brain=baseline,
    )

    fallback = deterministic_fallback(
        baseline,
        envelope=envelope,
        reason="invalid model output",
        llm_status="invalid_response",
    )

    assert fallback["situation_summary"] == baseline["situation_summary"]
    assert "llm_situation_assessment" not in fallback
    assert "deterministic_situation_summary" not in fallback
