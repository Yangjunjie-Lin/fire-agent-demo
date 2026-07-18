"""Deterministic HITL release receipt bound to the Safety decision."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.serialization import (
    canonical_sha256,
    normalize_unordered_safety_collections,
)
from fire_agent_demo.shared.identifiers import validate_canonical_identifier


def _records(value: Any) -> list[dict[str, Any]]:
    if not (
        isinstance(value, list)
        and all(isinstance(item, dict) for item in value)
    ):
        return []
    return [deepcopy(item) for item in value]


def _ids(records: list[dict[str, Any]], *keys: str) -> list[str]:
    values: list[str] = []
    for record in records:
        raw = next((record.get(key) for key in keys if record.get(key)), None)
        if raw is not None:
            values.append(
                validate_canonical_identifier(raw, field=keys[0])
            )
    return values


def build_hitl_release_receipt(
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
) -> dict[str, Any]:
    """Build the unchanged Proof-Carrying Output Assurance receipt without depending on the output stage."""

    required = sorted(
        set(
            _ids(
                _records(safety_result.get("required_confirmations")),
                "confirmation_id",
                "id",
            )
        )
    )
    tasks = _records(hitl_result.get("confirmation_tasks"))
    by_status = {
        status: sorted(
            {
                validate_canonical_identifier(
                    item.get("confirmation_id"),
                    field="confirmation_id",
                )
                for item in tasks
                if str(item.get("status") or "pending") == status
                and item.get("confirmation_id")
            }
        )
        for status in ("approved", "rejected", "pending")
    }
    task_ids = set(
        by_status["approved"] + by_status["rejected"] + by_status["pending"]
    )
    missing = sorted(set(required) - task_ids)
    pending = sorted(set(by_status["pending"] + missing))
    all_resolved = (
        not pending
        and not by_status["rejected"]
        and set(required).issubset(set(by_status["approved"]))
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
    """Rebuild and compare a HITL receipt."""

    return build_hitl_release_receipt(safety_result, hitl_result) == receipt


__all__ = ["build_hitl_release_receipt", "verify_hitl_release_receipt"]
