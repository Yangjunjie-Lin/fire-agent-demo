"""Canonical authority projection for Composer M3."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from fire_agent_demo.agent.safety.serialization import (
    canonical_sha256,
    normalize_unordered_safety_collections,
)
from fire_agent_demo.composition.sanitizer import validate_canonical_id


def _records(value: Any) -> list[dict[str, Any]]:
    return [deepcopy(item) for item in value] if isinstance(value, list) and all(
        isinstance(item, dict) for item in value
    ) else []


def _ids(records: list[dict[str, Any]], *keys: str) -> list[str]:
    values: list[str] = []
    for record in records:
        raw = next((record.get(key) for key in keys if record.get(key)), None)
        if raw is not None:
            values.append(validate_canonical_id(raw, field=keys[0]))
    return values


def build_hitl_release_receipt(
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
) -> dict[str, Any]:
    required = sorted(
        set(_ids(_records(safety_result.get("required_confirmations")), "confirmation_id", "id"))
    )
    tasks = _records(hitl_result.get("confirmation_tasks"))
    by_status = {
        status: sorted(
            {
                validate_canonical_id(item.get("confirmation_id"), field="confirmation_id")
                for item in tasks
                if str(item.get("status") or "pending") == status
                and item.get("confirmation_id")
            }
        )
        for status in ("approved", "rejected", "pending")
    }
    task_ids = set(by_status["approved"] + by_status["rejected"] + by_status["pending"])
    missing = sorted(set(required) - task_ids)
    pending = sorted(set(by_status["pending"] + missing))
    all_resolved = not pending and not by_status["rejected"] and set(required).issubset(
        set(by_status["approved"])
    )
    operator = hitl_result.get("operator_decision")
    operator = operator if isinstance(operator, dict) else {}
    release_eligible = bool(
        all_resolved
        and operator.get("final_response_allowed") is True
        and hitl_result.get("real_world_execution_allowed") is False
    )
    safety_hash = canonical_sha256(
        normalize_unordered_safety_collections(safety_result)
    )
    core = {
        "receipt_schema_version": "hitl-release-receipt-v1",
        "required_confirmation_ids": required,
        "approved_confirmation_ids": by_status["approved"],
        "rejected_confirmation_ids": by_status["rejected"],
        "pending_confirmation_ids": pending,
        "operator_identity_status": (
            "recorded"
            if any(item.get("operator") for item in tasks)
            else "not_required_or_not_recorded"
        ),
        "all_required_confirmations_resolved": all_resolved,
        "release_eligible": release_eligible,
        "safety_result_sha256": safety_hash,
        "real_world_execution_allowed": False,
    }
    return {**core, "receipt_sha256": canonical_sha256(core)}


def verify_hitl_release_receipt(
    receipt: dict[str, Any],
    *,
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
) -> bool:
    expected = build_hitl_release_receipt(safety_result, hitl_result)
    return expected == receipt


def project_authority(
    *,
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
    escp_result: dict[str, Any] | None = None,
    evidence_registry: dict[str, Any] | None = None,
    risk_assessment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Project only M2/HITL canonical authority fields and validate aliases."""

    escp_result = escp_result or {}
    evidence_registry = evidence_registry or {}
    risk_assessment = risk_assessment or safety_result.get("risk_assessment") or {}
    canonical_names = (
        "safety_approved_actions",
        "conditionally_approved_actions",
        "blocked_actions",
        "revision_required_actions",
        "hitl_pending_actions",
    )
    canonical_available = all(name in safety_result for name in canonical_names)
    approved = _records(safety_result.get("safety_approved_actions"))
    conditional = _records(safety_result.get("conditionally_approved_actions"))
    blocked = _records(safety_result.get("blocked_actions"))
    revision = _records(safety_result.get("revision_required_actions"))
    pending = _records(safety_result.get("hitl_pending_actions"))
    action_decisions = _records(safety_result.get("action_decisions"))

    action_ids = {
        "safety_approved_actions": _ids(approved, "action_id"),
        "conditionally_approved_actions": _ids(conditional, "action_id"),
        "blocked_actions": _ids(blocked, "action_id", "blocked_action_id"),
        "revision_required_actions": _ids(revision, "action_id"),
        "hitl_pending_actions": _ids(pending, "action_id"),
    }
    aliases = _records(safety_result.get("approved_candidate_actions"))
    compatibility_ids = set(_ids(aliases, "action_id"))
    expected_compatibility = set(
        action_ids["safety_approved_actions"]
        + action_ids["conditionally_approved_actions"]
    )
    compatibility_consistent = compatibility_ids == expected_compatibility

    selected_actions = _records(escp_result.get("selected_actions"))
    selected_ids = _ids(selected_actions, "action_id")
    authoritative_ids = set(
        action_ids["safety_approved_actions"]
        + action_ids["conditionally_approved_actions"]
        + action_ids["blocked_actions"]
        + action_ids["revision_required_actions"]
    )
    escp_consistent = not selected_ids or authoritative_ids.issubset(set(selected_ids))

    receipt = hitl_result.get("hitl_release_receipt")
    if not isinstance(receipt, dict):
        receipt = build_hitl_release_receipt(safety_result, hitl_result)
    receipt_valid = verify_hitl_release_receipt(
        receipt, safety_result=safety_result, hitl_result=hitl_result
    )
    evidence_ids = sorted(
        {
            str(identifier)
            for key in ("rule_ids", "evidence_ids", "state_ids")
            for identifier in (
                evidence_registry.get(key, [])
                if isinstance(evidence_registry.get(key), list)
                else []
            )
        }
    )
    decision_map = {
        str(item.get("action_id")): item
        for item in action_decisions
        if item.get("action_id")
    }
    return {
        "canonical_available": canonical_available,
        "compatibility_consistent": compatibility_consistent,
        "escp_consistent": escp_consistent,
        "authority_valid": bool(
            canonical_available and compatibility_consistent and escp_consistent
        ),
        "safety_decision_status": safety_result.get("decision_status"),
        "safety_approved_actions": approved,
        "conditionally_approved_actions": conditional,
        "blocked_actions": blocked,
        "revision_required_actions": revision,
        "hitl_pending_actions": pending,
        "action_decisions": action_decisions,
        "action_decision_by_id": decision_map,
        "required_confirmations": _records(safety_result.get("required_confirmations")),
        "safety_obligations": _records(safety_result.get("safety_obligations")),
        "policy_trace": deepcopy(safety_result.get("policy_trace") or {}),
        "safety_certificate": deepcopy(safety_result.get("assurance_certificate") or {}),
        "hitl_release_receipt": deepcopy(receipt),
        "hitl_receipt_valid": receipt_valid,
        "hitl_status": hitl_result.get("status"),
        "hitl_release_eligible": bool(receipt.get("release_eligible")),
        "escp_selected_action_ids": selected_ids,
        "evidence_registry_ids": evidence_ids,
        "risk_assessment": deepcopy(risk_assessment),
        "risk_level": str(risk_assessment.get("risk_level") or "unknown").lower(),
        "hashes": {
            "safety_result_sha256": canonical_sha256(
                normalize_unordered_safety_collections(safety_result)
            ),
            "hitl_result_sha256": canonical_sha256(
                normalize_unordered_safety_collections(hitl_result)
            ),
            "risk_assessment_sha256": canonical_sha256(risk_assessment),
            "evidence_registry_sha256": canonical_sha256(
                normalize_unordered_safety_collections(evidence_registry)
            ),
        },
        "real_world_execution_allowed": False,
    }


__all__ = [
    "build_hitl_release_receipt",
    "project_authority",
    "verify_hitl_release_receipt",
]
