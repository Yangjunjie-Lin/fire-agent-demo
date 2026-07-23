from __future__ import annotations

from copy import deepcopy
from typing import Any


FIXED_TIME = "2026-01-02T03:04:05+00:00"


def fixed_clock() -> str:
    return FIXED_TIME


def _rule_support(action_id: str, rule_id: str) -> dict[str, Any]:
    return {
        "id": rule_id,
        "exists": True,
        "record": {
            "rule_id": rule_id,
            "review_status": "verified",
            "provenance": {"source": "offline_fixture"},
            "authority": "policy_bundle",
            "source_version": "rule-v1",
        },
        "entailment_status": "supports",
        "entailment_confidence": 1.0,
        "review_valid": True,
        "applicable": True,
        "action_id": action_id,
    }


def make_runtime_result() -> dict[str, Any]:
    prepare = {
        "action_id": "ACT_PREPARE",
        "action_type": "verification",
        "title": "Prepare verified context",
        "critical": True,
        "dependencies": [],
        "preconditions": [],
        "supporting_rule_ids": ["RULE_PREPARE"],
        "supporting_evidence_chunk_ids": [],
        "supporting_state_ids": [],
        "requires_human_confirmation": False,
        "confirmation_ids": [],
        "rationale_reference": "TRACE_RATIONALE_PREPARE",
    }
    inspect = {
        "action_id": "ACT_INSPECT",
        "action_type": "verification",
        "title": "Inspect equipment state",
        "critical": True,
        "dependencies": ["ACT_PREPARE"],
        "preconditions": [
            {"id": "PRE_EQUIPMENT_ACCESS", "satisfied": True, "hard": True}
        ],
        "supporting_rule_ids": ["RULE_INSPECT"],
        "supporting_evidence_chunk_ids": ["EVID_INSPECT"],
        "supporting_state_ids": ["STATE_EQUIPMENT"],
        "requires_human_confirmation": True,
        "confirmation_ids": ["CONFIRM_INSPECT"],
        "rationale_reference": "TRACE_RATIONALE_INSPECT",
    }
    prepare_proof = {
        "action_id": "ACT_PREPARE",
        "support_path_id": "SUPPORT_PREPARE",
        "support_status": "verified",
        "support_score": 1.0,
        "rule_supports": [_rule_support("ACT_PREPARE", "RULE_PREPARE")],
        "evidence_supports": [],
        "state_supports": [],
        "incident_fact_supports": [],
        "precondition_checks": [],
        "contradiction_checks": [],
        "stale_state_ids": [],
        "conflicting_state_ids": [],
    }
    inspect_proof = {
        "action_id": "ACT_INSPECT",
        "support_path_id": "SUPPORT_INSPECT",
        "support_status": "verified",
        "support_score": 1.0,
        "rule_supports": [_rule_support("ACT_INSPECT", "RULE_INSPECT")],
        "evidence_supports": [
            {
                "id": "EVID_INSPECT",
                "exists": True,
                "record": {
                    "evidence_id": "EVID_INSPECT",
                    "document_id": "DOC_INSPECT",
                    "review_status": "verified",
                    "provenance": {"source": "offline_fixture"},
                    "authority": "evidence_registry",
                    "source_version": "evidence-v1",
                },
                "entailment_status": "supports",
                "entailment_confidence": 1.0,
                "review_valid": True,
                "entails": True,
            }
        ],
        "state_supports": [
            {
                "id": "STATE_EQUIPMENT",
                "exists": True,
                "record": {
                    "state_id": "STATE_EQUIPMENT",
                    "entity_id": "EQUIPMENT_1",
                    "status": "ready",
                    "is_stale": False,
                    "unresolved_conflict": False,
                    "review_status": "verified",
                    "source_reliability": 0.95,
                    "source_version": "state-v1",
                    "observed_at": FIXED_TIME,
                    "valid_until": "2026-01-02T03:05:05+00:00",
                    "provenance": {"source": "offline_fixture"},
                },
                "entailment_status": "supports",
                "valid": True,
            }
        ],
        "incident_fact_supports": [],
        "precondition_checks": [
            {"precondition": "PRE_EQUIPMENT_ACCESS", "satisfied": True, "hard": True}
        ],
        "contradiction_checks": [],
        "stale_state_ids": [],
        "conflicting_state_ids": [],
    }
    plan = {
        "plan_id": "PLAN_INITIAL",
        "ordered_action_ids": ["ACT_PREPARE", "ACT_INSPECT"],
        "dependencies": [
            {"action_id": "ACT_PREPARE", "depends_on": []},
            {"action_id": "ACT_INSPECT", "depends_on": ["ACT_PREPARE"]},
        ],
        "preconditions": [
            {"action_id": "ACT_PREPARE", "preconditions": []},
            {
                "action_id": "ACT_INSPECT",
                "preconditions": deepcopy(inspect["preconditions"]),
            },
        ],
    }
    return {
        "schema_version": "pipeline-result-v1",
        "scene_id": "SCENE_FIXTURE",
        "incident_id": "INCIDENT_FIXTURE",
        "trace_id": "TRACE_FIXTURE",
        "run_id": "RUN_FIXTURE",
        "created_at": FIXED_TIME,
        "agent_output": {
            "action_catalog": [deepcopy(prepare), deepcopy(inspect)],
            "candidate_actions": [deepcopy(prepare), deepcopy(inspect)],
            "decision_envelope": {
                "mandatory_actions": ["ACT_PREPARE", "ACT_INSPECT"],
                "forbidden_action_ids": [],
                "mandatory_blocked_actions": [],
                "mandatory_confirmation_ids": ["CONFIRM_INSPECT"],
            },
        },
        "escp_result": {
            "schema_version": "escp-agent-decision-v1",
            "candidate_plans": [plan],
            "selected_plan_id": "PLAN_INITIAL",
            "selected_actions": [deepcopy(prepare), deepcopy(inspect)],
            "proof_carrying_supports": [prepare_proof, inspect_proof],
            "required_confirmations": ["CONFIRM_INSPECT"],
            "verification_result": {
                "plan_valid": True,
                "schema_valid": True,
                "verifier_decision": "accept",
                "stale_state_ids": [],
                "conflicting_state_ids": [],
                "unmet_preconditions": [],
                "real_world_execution_allowed": False,
            },
            "real_world_execution_allowed": False,
        },
        "evidence_registry": {"schema_version": "evidence-registry-v2"},
        "safety_result": {
            "schema_version": "safety-decision-v2",
            "decision_status": "approved_with_confirmation",
            "safety_approved_actions": [deepcopy(prepare)],
            "conditionally_approved_actions": [deepcopy(inspect)],
            "approved_candidate_actions": [deepcopy(prepare), deepcopy(inspect)],
            "blocked_actions": [],
            "blocked_actions_enforced": [],
            "required_confirmations": [
                {
                    "confirmation_id": "CONFIRM_INSPECT",
                    "action_ids": ["ACT_INSPECT"],
                    "status": "pending",
                    "priority": "high",
                }
            ],
            "action_authority_source": "escp_verified_selected_actions",
            "real_world_execution_allowed": False,
            "policy_trace": {
                "policy_bundle_id": "POLICY_BUNDLE_V1",
                "policy_bundle_sha256": "POLICY_SHA256_V1",
            },
        },
        "hitl_result": {
            "status": "human_confirmed",
            "hitl_release_receipt": {
                "receipt_schema_version": "hitl-release-receipt-v1",
                "required_confirmation_ids": ["CONFIRM_INSPECT"],
                "approved_confirmation_ids": ["CONFIRM_INSPECT"],
                "rejected_confirmation_ids": [],
                "pending_confirmation_ids": [],
                "all_required_confirmations_resolved": True,
                "release_eligible": True,
                "receipt_sha256": "HITL_RECEIPT_SHA256_V1",
            },
        },
        "final_gate_result": {
            "schema_version": "final-gate-decision-v3",
            "release_status": "released_with_disclosures",
            "final_status": "released_with_disclosures",
            "action_briefing_released": True,
            "visible_actions": [deepcopy(prepare), deepcopy(inspect)],
            "real_world_execution_allowed": False,
            "release_certificate": {
                "certificate_id": "RELEASE_CERT_FIXTURE",
                "certificate_schema_version": "final-release-assurance-certificate-v1",
            },
        },
        "resource_bundle_version": "RESOURCE_BUNDLE_V1",
        "policy_bundle_version": "POLICY_BUNDLE_V1",
        "verifier_versions": {
            "escp": "escp-verifier-v1",
            "safety": "safety-decision-v2",
            "hitl": "hitl-release-receipt-v1",
            "final_gate": "final-gate-decision-v3",
        },
        "real_world_execution_allowed": False,
        "allow_persist": False,
    }


def make_state_input() -> dict[str, Any]:
    return {
        "current_state": {
            "equipment": {
                "EQUIPMENT_1": {
                    "status": "ready",
                    "confidence": 0.95,
                    "freshness": "fresh",
                }
            }
        },
        "snapshot_version": 1,
        "captured_at": FIXED_TIME,
        "source_event_ids": ["STATE_EVENT_FIXTURE"],
        "source_versions": {"EQUIPMENT_1": "state-v1"},
        "completeness_status": "COMPLETE",
        "confidence_summary": {"minimum": 0.95},
        "conflict_summary": {},
        "freshness_summary": {"EQUIPMENT_1": "fresh"},
    }


__all__ = ["FIXED_TIME", "fixed_clock", "make_runtime_result", "make_state_input"]
