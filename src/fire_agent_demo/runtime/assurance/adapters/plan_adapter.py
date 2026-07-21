"""Compile one immutable PlanVersion from a normalized ESCP result."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable

from ..contracts import (
    PLAN_VERSION_SCHEMA_VERSION_V2,
    NormalizedAssuranceRuntimeResult,
    PlanVersion,
    stable_hash,
    utc_iso,
)
from ..contracts.common import stable_record_hash
from ..contracts.plan import plan_hash_projection
from .errors import CatalogViolationError, NormalizationError, PlanOrderingError


IdGenerator = Callable[[str, Any], str]


def deterministic_id(prefix: str, value: Any) -> str:
    return f"{prefix}_{stable_hash(value)[:24].upper()}"


def compile_plan_version(
    normalized_result: NormalizedAssuranceRuntimeResult,
    *,
    parent_plan_version_id: str | None = None,
    planning_mode: str = "INITIAL",
    version_number: int = 1,
    clock: Callable[[], Any],
    id_generator: IdGenerator | None = None,
) -> PlanVersion:
    """Compile existing ESCP authority; no planning or action creation occurs."""
    errors = normalized_result.normalization_errors
    if any(
        item.startswith("catalog_external") or item.startswith("duplicate_action")
        for item in errors
    ):
        raise CatalogViolationError("; ".join(errors))
    if any(item.startswith(("ordering_", "cyclic_ordering")) for item in errors):
        raise PlanOrderingError("; ".join(errors))
    if normalized_result.normalization_status == "INVALID":
        raise NormalizationError("; ".join(errors) or "normalized result is invalid")
    if not normalized_result.plan_steps:
        raise NormalizationError("selected plan has no executable catalog steps")
    generator = id_generator or deterministic_id
    plan_id = str(normalized_result.selected_plan.get("plan_id") or "")
    if not plan_id:
        raise NormalizationError("selected plan is missing plan_id")
    version_seed = {
        "plan_id": plan_id,
        "version_number": version_number,
        "parent_plan_version_id": parent_plan_version_id,
        "scene_id": normalized_result.scene_id,
        "incident_id": normalized_result.incident_id,
        "based_on_snapshot_id": (
            normalized_result.state_snapshot.get("snapshot_id")
            if isinstance(normalized_result.state_snapshot, dict)
            else None
        ),
        "steps": [
            {
                "step_id": item["step_id"],
                "action_id": item["action_id"],
                "ordinal": item["ordinal"],
                "status": item["status"],
                "predecessor_step_ids": item["predecessor_step_ids"],
                "dependency_step_ids": item["dependency_step_ids"],
            }
            for item in normalized_result.plan_steps
        ],
        "resource_bundle_version": normalized_result.resource_bundle_version,
        "policy_bundle_version": normalized_result.policy_bundle_version,
    }
    plan_version_id = generator("PLANV", version_seed)
    created = utc_iso(clock())
    plan_valid = normalized_result.escp_verification.get("plan_valid")
    verification_status = (
        "VERIFIED"
        if plan_valid is True
        else "INVALID"
        if plan_valid is False
        else "INCOMPLETE"
    )
    provenance = {
        "compiler": "compile_plan_version",
        "authority": "escp",
        "trace_id": normalized_result.trace_id,
        "run_id": normalized_result.run_id,
        "resource_bundle_version": normalized_result.resource_bundle_version,
        "policy_bundle_version": normalized_result.policy_bundle_version,
        "verifier_versions": deepcopy(normalized_result.verifier_versions),
        "source_artifacts": deepcopy(normalized_result.source_artifacts),
    }
    payload = {
        "plan_id": plan_id,
        "plan_version_id": plan_version_id,
        "version_number": version_number,
        "parent_plan_version_id": parent_plan_version_id,
        "scene_id": normalized_result.scene_id,
        "incident_id": normalized_result.incident_id,
        "based_on_snapshot_id": (
            normalized_result.state_snapshot.get("snapshot_id")
            if isinstance(normalized_result.state_snapshot, dict)
            else None
        ),
        "trigger_event_ids": sorted(
            str(item)
            for item in (
                normalized_result.state_snapshot.get("source_event_ids", [])
                if isinstance(normalized_result.state_snapshot, dict)
                else []
            )
        ),
        "planning_mode": planning_mode,
        "plan_steps": deepcopy(normalized_result.plan_steps),
        "completed_step_ids": deepcopy(normalized_result.completed_step_ids),
        "candidate_source": "existing_escp_selected_plan",
        "agent_brain_trace_id": normalized_result.trace_id,
        "escp_result_id": generator(
            "ESCPRESULT",
            {
                "trace_id": normalized_result.trace_id,
                "plan_id": plan_id,
                "verification": normalized_result.escp_verification,
            },
        ),
        "verification_status": verification_status,
        "release_status": "NOT_ELIGIBLE",
        "plan_hash": "",
        "real_world_execution_allowed": False,
        "schema_version": PLAN_VERSION_SCHEMA_VERSION_V2,
        "created_at": created,
        "updated_at": created,
        "source": "normalized_escp_adapter",
        "provenance": provenance,
        "metadata": {},
    }
    payload["plan_hash"] = stable_record_hash(plan_hash_projection(payload))
    return PlanVersion(**payload)


__all__ = ["IdGenerator", "compile_plan_version", "deterministic_id"]
