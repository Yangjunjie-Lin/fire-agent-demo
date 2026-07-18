from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest


EVALUATION_TIME = "2026-07-18T12:00:00+08:00"


def build_payload(
    *,
    action_id: str = "ACT_VERIFY_ROUTE",
    support_status: str = "verified",
    critical: bool = False,
    requires_confirmation: bool = False,
    with_state: bool = False,
) -> dict[str, Any]:
    rule_ids = ["RULE_ROUTE_1"]
    state_ids = ["STATE_ROUTE_A"] if with_state else []
    action = {
        "action_id": action_id,
        "action_type": "verification",
        "title": "Verify route status",
        "severity": "critical" if critical else "medium",
        "critical": critical,
        "priority": "high" if critical else "low",
        "targets": ["ROUTE_A"],
        "dependencies": [],
        "preconditions": [],
        "supporting_rule_ids": rule_ids,
        "supporting_evidence_chunk_ids": [],
        "supporting_state_ids": state_ids,
        "requires_human_confirmation": requires_confirmation,
        "confirmation_ids": ["CONFIRM_ROUTE"] if requires_confirmation else [],
    }
    proof = {
        "action_id": action_id,
        "support_status": support_status,
        "support_score": 1.0 if support_status == "verified" else 0.4,
        "rule_ids": rule_ids,
        "evidence_chunk_ids": [],
        "state_ids": state_ids,
        "verification_errors": [],
        "precondition_checks": [],
        "contradiction_checks": [],
    }
    plan = {
        "plan_id": "PLAN_PRIMARY",
        "ordered_action_ids": [action_id],
        "dependencies": [{"action_id": action_id, "depends_on": []}],
        "preconditions": [{"action_id": action_id, "preconditions": []}],
    }
    confirmation = {
        "confirmation_id": "CONFIRM_ROUTE",
        "action_ids": [action_id],
        "status": "pending",
        "completed": False,
        "priority": "high",
        "question": "Confirm route status?",
        "reason": "Route confirmation policy.",
    }
    state = {
        "state_id": "STATE_ROUTE_A",
        "entity_id": "ROUTE_A",
        "entity_type": "route",
        "status": "available",
        "observed_at": "2026-07-18T11:59:30+08:00",
        "valid_until": "2026-07-18T12:01:00+08:00",
        "ttl_seconds": 60,
        "source_reliability": 0.9,
        "review_status": "verified",
        "is_stale": False,
        "conflicts_with": [],
        "supports": [action_id],
        "provenance": "test_dynamic_state",
    }
    escp = {
        "schema_version": "escp-agent-decision-v1",
        "candidate_plans": [plan],
        "selected_plan_id": "PLAN_PRIMARY",
        "selected_actions": [deepcopy(action)],
        "proof_carrying_supports": [deepcopy(proof)],
        "unresolved_uncertainties": [],
        "evidence_gaps": [],
        "state_conflicts": [],
        "required_confirmations": ["CONFIRM_ROUTE"] if requires_confirmation else [],
        "verification_result": {
            "plan_valid": True,
            "schema_valid": True,
            "revision_allowed": False,
            "requires_human_confirmation": requires_confirmation,
            "real_world_execution_allowed": False,
        },
        "revision_count": 0,
        "retrieval_policy": {"retrieval_level": "R0", "llm_controlled": False},
        "real_world_execution_allowed": False,
        "next_stage": "safety_checker",
    }
    envelope = {
        "mandatory_actions": [action_id] if critical else [],
        "forbidden_action_ids": [],
        "mandatory_blocked_actions": [],
        "mandatory_confirmation_ids": ["CONFIRM_ROUTE"] if requires_confirmation else [],
    }
    return {
        "stage": "agent_brain_v1",
        "planning_authority": "escp",
        "next_stage": "escp",
        "candidate_actions": [deepcopy(action)],
        "upstream_candidate_actions": [deepcopy(action)],
        "escp_selected_actions": [deepcopy(action)],
        "action_catalog": [deepcopy(action)],
        "proof_carrying_supports": [deepcopy(proof)],
        "escp_decision": escp,
        "decision_envelope": envelope,
        "blocked_actions": [],
        "missing_confirmations": [confirmation] if requires_confirmation else [],
        "requires_human_confirmation": requires_confirmation,
        "situation_summary": {
            "risk_level": "high" if critical else "low",
            "fire_type": "ordinary_fire",
            "smoke_level": "low",
            "blocked_routes": [],
        },
        "dynamic_state_used": {},
        "evidence_registry": {
            "schema_version": "evidence-registry-v2",
            "rules": [
                {
                    "rule_id": "RULE_ROUTE_1",
                    "review_status": "verified",
                    "supports": [action_id],
                    "provenance": "test_rule",
                }
            ],
            "rule_ids": ["RULE_ROUTE_1"],
            "evidence": [],
            "evidence_ids": [],
            "states": [state] if with_state else [],
            "state_ids": state_ids,
            "confirmations": [confirmation] if requires_confirmation else [],
        },
        "risk_assessment": {
            "risk_level": "critical" if critical else "low",
            "risk_severity_score": 0.8 if critical else 0.1,
            "confidence_score": 0.9,
            "decision_gate": (
                "critical_risk_requires_human_confirmation"
                if requires_confirmation
                else "assistive_response_allowed_with_monitoring"
            ),
        },
        "real_world_execution_allowed": False,
    }


@pytest.fixture
def safe_payload() -> dict[str, Any]:
    return build_payload()


@pytest.fixture
def state_payload() -> dict[str, Any]:
    return build_payload(with_state=True)
