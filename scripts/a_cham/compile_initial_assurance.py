"""Offline Prompt 3 initial-assurance compilation demo.

Usage requires the repository source path, for example:
``PYTHONPATH=src python scripts/a_cham/compile_initial_assurance.py --db demo.sqlite``
The script never calls a model or external service.  The SQLite path is an
explicit local research output selected by the caller.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from fire_agent_demo.runtime.assurance.adapters import (
    InitialAssuranceCompilationService,
)
from fire_agent_demo.runtime.assurance.storage import connect_assurance_database


FIXED_TIME = "2026-01-02T03:04:05+00:00"


def _fixture() -> tuple[dict[str, Any], dict[str, Any]]:
    action = {
        "action_id": "ACT_OFFLINE_INSPECT",
        "action_type": "verification",
        "title": "Offline inspection",
        "critical": True,
        "dependencies": [],
        "preconditions": [{"id": "PRE_ACCESS", "satisfied": True, "hard": True}],
        "supporting_rule_ids": ["RULE_OFFLINE"],
        "supporting_evidence_chunk_ids": ["EVID_OFFLINE"],
        "supporting_state_ids": ["STATE_OFFLINE"],
        "requires_human_confirmation": False,
        "confirmation_ids": [],
    }
    proof = {
        "action_id": action["action_id"],
        "support_status": "verified",
        "support_score": 1.0,
        "rule_supports": [
            {
                "id": "RULE_OFFLINE",
                "exists": True,
                "record": {
                    "review_status": "verified",
                    "provenance": {"source": "fixture"},
                    "source_version": "rule-v1",
                    "authority": "policy",
                },
                "entailment_status": "supports",
                "entailment_confidence": 1.0,
                "review_valid": True,
                "applicable": True,
            }
        ],
        "evidence_supports": [
            {
                "id": "EVID_OFFLINE",
                "exists": True,
                "record": {
                    "review_status": "verified",
                    "provenance": {"source": "fixture"},
                    "source_version": "evidence-v1",
                    "authority": "registry",
                },
                "entailment_status": "supports",
                "entailment_confidence": 1.0,
                "review_valid": True,
                "entails": True,
            }
        ],
        "state_supports": [
            {
                "id": "STATE_OFFLINE",
                "exists": True,
                "record": {
                    "is_stale": False,
                    "unresolved_conflict": False,
                    "review_status": "verified",
                    "source_version": "state-v1",
                    "provenance": {"source": "fixture"},
                },
                "entailment_status": "supports",
                "valid": True,
            }
        ],
        "incident_fact_supports": [],
        "precondition_checks": [
            {"precondition": "PRE_ACCESS", "satisfied": True, "hard": True}
        ],
        "contradiction_checks": [],
    }
    runtime = {
        "schema_version": "offline-runtime-fixture-v1",
        "scene_id": "SCENE_OFFLINE",
        "incident_id": "INCIDENT_OFFLINE",
        "trace_id": "TRACE_OFFLINE",
        "run_id": "RUN_OFFLINE",
        "created_at": FIXED_TIME,
        "agent_output": {
            "action_catalog": [action],
            "candidate_actions": [action],
            "decision_envelope": {
                "mandatory_actions": [action["action_id"]],
                "forbidden_action_ids": [],
                "mandatory_blocked_actions": [],
                "mandatory_confirmation_ids": [],
            },
        },
        "escp_result": {
            "schema_version": "escp-agent-decision-v1",
            "candidate_plans": [
                {
                    "plan_id": "PLAN_OFFLINE",
                    "ordered_action_ids": [action["action_id"]],
                    "dependencies": [
                        {"action_id": action["action_id"], "depends_on": []}
                    ],
                    "preconditions": [
                        {
                            "action_id": action["action_id"],
                            "preconditions": action["preconditions"],
                        }
                    ],
                }
            ],
            "selected_plan_id": "PLAN_OFFLINE",
            "selected_actions": [action],
            "proof_carrying_supports": [proof],
            "required_confirmations": [],
            "verification_result": {
                "plan_valid": True,
                "schema_valid": True,
                "verifier_decision": "accept",
                "real_world_execution_allowed": False,
            },
            "real_world_execution_allowed": False,
        },
        "safety_result": {
            "schema_version": "safety-decision-v2",
            "decision_status": "approved",
            "safety_approved_actions": [action],
            "conditionally_approved_actions": [],
            "blocked_actions": [],
            "blocked_actions_enforced": [],
            "required_confirmations": [],
            "action_authority_source": "escp_verified_selected_actions",
            "real_world_execution_allowed": False,
            "policy_trace": {"policy_bundle_id": "POLICY_OFFLINE"},
        },
        "hitl_result": {
            "status": "human_confirmation_not_required",
            "hitl_release_receipt": {
                "receipt_schema_version": "hitl-release-receipt-v1",
                "all_required_confirmations_resolved": True,
                "approved_confirmation_ids": [],
                "rejected_confirmation_ids": [],
                "pending_confirmation_ids": [],
            },
        },
        "final_gate_result": {
            "schema_version": "final-gate-decision-v3",
            "release_status": "released",
            "final_status": "released",
            "action_briefing_released": True,
            "hitl_receipt_valid": True,
        },
        "resource_bundle_version": "RESOURCE_OFFLINE",
        "policy_bundle_version": "POLICY_OFFLINE",
        "verifier_versions": {
            "escp": "escp-v1",
            "safety": "safety-v2",
            "hitl": "hitl-v1",
            "final_gate": "final-v3",
        },
        "real_world_execution_allowed": False,
        "allow_persist": False,
    }
    state = {
        "current_state": {
            "equipment": {"EQUIPMENT_OFFLINE": {"status": "ready", "confidence": 1.0}}
        },
        "snapshot_version": 1,
        "captured_at": FIXED_TIME,
        "source_versions": {"EQUIPMENT_OFFLINE": "state-v1"},
    }
    return runtime, state


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        required=True,
        type=Path,
        help="explicit local SQLite research database path",
    )
    parser.add_argument(
        "--input",
        type=Path,
        help="optional JSON runtime result; otherwise use deterministic fixture",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="compile without writing assurance records",
    )
    args = parser.parse_args()
    if args.input:
        runtime = json.loads(args.input.read_text(encoding="utf-8"))
        state = runtime.pop("state_input", None)
    else:
        runtime, state = _fixture()
    connection = connect_assurance_database(args.db)
    try:
        result = InitialAssuranceCompilationService(
            connection, clock=lambda: FIXED_TIME
        ).compile_and_persist(runtime, state_input=state, dry_run=args.dry_run)
        counts: dict[str, int] = {}
        for dependency in result.plan_dependencies:
            counts[dependency.dependency_type] = (
                counts.get(dependency.dependency_type, 0) + 1
            )
        certificate_counts: dict[str, int] = {}
        for certificate in result.assurance_certificates:
            certificate_counts[certificate.certificate_type] = (
                certificate_counts.get(certificate.certificate_type, 0) + 1
            )
        print(
            json.dumps(
                {
                    "snapshot_id": result.state_snapshot.snapshot_id
                    if result.state_snapshot
                    else None,
                    "plan_version_id": result.plan_version.plan_version_id,
                    "plan_hash": result.plan_version.plan_hash,
                    "dependency_count_by_type": dict(sorted(counts.items())),
                    "certificate_count_by_type": dict(
                        sorted(certificate_counts.items())
                    ),
                    "dependency_compilation_status": result.dependency_compilation_report.status,
                    "plan_certificate_status": next(
                        item.verification_status
                        for item in result.assurance_certificates
                        if item.certificate_type == "PLAN"
                    ),
                    "release_eligibility": next(
                        item.release_eligibility
                        for item in result.assurance_certificates
                        if item.certificate_type == "PLAN"
                    ),
                    "warnings": list(result.warnings),
                    "errors": list(result.errors),
                    "already_exists": result.already_exists,
                    "dry_run": result.dry_run,
                },
                ensure_ascii=False,
                sort_keys=True,
                indent=2,
            )
        )
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
