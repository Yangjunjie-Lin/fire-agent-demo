"""Strict local ESCP output validation."""

from __future__ import annotations

from typing import Any

REQUIRED_FIELDS = (
    "schema_version",
    "candidate_plans",
    "selected_plan_id",
    "selected_actions",
    "proof_carrying_supports",
    "unresolved_uncertainties",
    "evidence_gaps",
    "state_conflicts",
    "required_confirmations",
    "verification_result",
    "revision_count",
)


def validate_espc_decision(payload: dict[str, Any]) -> list[str]:
    errors = [f"missing field: {key}" for key in REQUIRED_FIELDS if key not in payload]
    if payload.get("schema_version") != "espc-agent-decision-v1":
        errors.append("invalid schema_version")
    for key in ("candidate_plans", "selected_actions", "proof_carrying_supports", "unresolved_uncertainties", "evidence_gaps", "state_conflicts", "required_confirmations"):
        if key in payload and not isinstance(payload[key], list):
            errors.append(f"{key} must be a list")
    if not isinstance(payload.get("verification_result"), dict):
        errors.append("verification_result must be an object")
    if not isinstance(payload.get("revision_count"), int) or not 0 <= payload.get("revision_count", -1) <= 1:
        errors.append("revision_count must be 0 or 1")
    return errors
