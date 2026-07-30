"""Immutable plan-version contract derived from existing ESCP output."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .common import (
    ContractValidationError,
    StrictContractMixin,
    canonical_json,
    require_dict,
    require_enum,
    require_list,
    require_optional_text,
    require_text,
    stable_record_hash,
    validate_common,
)


PLAN_VERSION_SCHEMA_VERSION = "a-cham-plan-version-v1"
PLAN_VERSION_SCHEMA_VERSION_V2 = "a-cham-plan-version-v2"
PLANNING_MODES = frozenset(
    {
        "INITIAL",
        "NO_OP",
        "LOCAL_REPAIR",
        "GLOBAL_REPLAN",
        "IMMEDIATE_SAFE_BLOCK",
        "FULL_PIPELINE_FALLBACK",
    }
)
VERIFICATION_STATUSES = frozenset(
    {"UNKNOWN", "INCOMPLETE", "VERIFIED", "INVALID", "REVOKED"}
)
RELEASE_STATUSES = frozenset({"UNKNOWN", "NOT_ELIGIBLE", "ELIGIBLE", "WITHHELD"})


def _string_list(value: Any, field: str) -> list[str]:
    values = require_list(value, field)
    result = [require_text(item, f"{field}[]") for item in values]
    if len(result) != len(set(result)):
        raise ContractValidationError(f"{field} must contain unique IDs")
    return result


def plan_hash_projection(payload: dict[str, Any]) -> dict[str, Any]:
    """Keep only authoritative v2 plan fields in the content hash."""
    steps = []
    for step in payload.get("plan_steps", []):
        if not isinstance(step, dict):
            continue
        steps.append(
            {
                "step_id": step.get("step_id"),
                "ordinal": step.get("ordinal", step.get("step_index")),
                "action_id": step.get("action_id"),
                "status": step.get("status"),
                "predecessor_step_ids": sorted(
                    str(item) for item in step.get("predecessor_step_ids", [])
                ),
                "dependency_step_ids": sorted(
                    str(item) for item in step.get("dependency_step_ids", [])
                ),
                "source_candidate_id": step.get("source_candidate_id"),
            }
        )
    provenance = (
        payload.get("provenance") if isinstance(payload.get("provenance"), dict) else {}
    )
    return {
        "plan_id": payload.get("plan_id"),
        "plan_version_id": payload.get("plan_version_id"),
        "version_number": payload.get("version_number"),
        "parent_plan_version_id": payload.get("parent_plan_version_id"),
        "scene_id": payload.get("scene_id"),
        "incident_id": payload.get("incident_id"),
        "based_on_snapshot_id": payload.get("based_on_snapshot_id"),
        "trigger_event_ids": sorted(
            str(item) for item in payload.get("trigger_event_ids", [])
        ),
        "planning_mode": payload.get("planning_mode"),
        "plan_steps": steps,
        "completed_step_ids": sorted(
            str(item) for item in payload.get("completed_step_ids", [])
        ),
        "candidate_source": payload.get("candidate_source"),
        "agent_brain_trace_id": payload.get("agent_brain_trace_id"),
        "escp_result_id": payload.get("escp_result_id"),
        "resource_bundle_version": provenance.get("resource_bundle_version"),
        "policy_bundle_version": provenance.get("policy_bundle_version"),
        "verifier_versions": provenance.get("verifier_versions", {}),
        "verification_status": payload.get("verification_status"),
        "release_status": payload.get("release_status"),
        "real_world_execution_allowed": payload.get("real_world_execution_allowed"),
        "schema_version": payload.get("schema_version"),
    }


@dataclass(frozen=True, slots=True)
class PlanVersion(StrictContractMixin):
    plan_id: str
    plan_version_id: str
    version_number: int
    parent_plan_version_id: str | None
    scene_id: str
    incident_id: str
    based_on_snapshot_id: str | None
    trigger_event_ids: list[str]
    planning_mode: str
    plan_steps: list[dict[str, Any]]
    completed_step_ids: list[str]
    candidate_source: str
    agent_brain_trace_id: str | None
    escp_result_id: str | None
    verification_status: str
    release_status: str
    plan_hash: str
    real_world_execution_allowed: bool
    schema_version: str
    created_at: str
    updated_at: str
    source: str
    provenance: dict[str, Any]
    metadata: dict[str, Any]

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        payload = self.to_dict()
        validate_common(payload, name="PlanVersion")
        for field in (
            "plan_id",
            "plan_version_id",
            "scene_id",
            "incident_id",
            "candidate_source",
            "plan_hash",
        ):
            require_text(payload[field], f"PlanVersion.{field}")
        if (
            not isinstance(payload["version_number"], int)
            or payload["version_number"] < 1
        ):
            raise ContractValidationError("PlanVersion.version_number must be positive")
        parent = require_optional_text(
            payload["parent_plan_version_id"], "PlanVersion.parent_plan_version_id"
        )
        if parent == payload["plan_version_id"]:
            raise ContractValidationError("PlanVersion cannot be its own parent")
        snapshot = require_optional_text(
            payload["based_on_snapshot_id"], "PlanVersion.based_on_snapshot_id"
        )
        del snapshot
        _string_list(payload["trigger_event_ids"], "PlanVersion.trigger_event_ids")
        require_enum(
            payload["planning_mode"], "PlanVersion.planning_mode", PLANNING_MODES
        )
        steps = require_list(payload["plan_steps"], "PlanVersion.plan_steps")
        step_ids: list[str] = []
        for index, step in enumerate(steps):
            record = require_dict(step, f"PlanVersion.plan_steps[{index}]")
            for field in ("step_id", "action_id", "ordinal"):
                if field not in record:
                    raise ContractValidationError(
                        f"PlanVersion.plan_steps[{index}] missing {field}"
                    )
            step_ids.append(
                require_text(record["step_id"], "PlanVersion.plan_steps.step_id")
            )
            require_text(record["action_id"], "PlanVersion.plan_steps.action_id")
            if not isinstance(record["ordinal"], int) or record["ordinal"] != index:
                raise ContractValidationError(
                    "PlanVersion.plan_steps ordinals must be contiguous"
                )
            canonical_json(record)
        if len(step_ids) != len(set(step_ids)):
            raise ContractValidationError(
                "PlanVersion.plan_steps step IDs must be unique"
            )
        completed = _string_list(
            payload["completed_step_ids"], "PlanVersion.completed_step_ids"
        )
        if not set(completed).issubset(set(step_ids)):
            raise ContractValidationError(
                "completed_step_ids must reference plan_steps"
            )
        for field in ("agent_brain_trace_id", "escp_result_id"):
            require_optional_text(payload[field], f"PlanVersion.{field}")
        require_enum(
            payload["verification_status"],
            "PlanVersion.verification_status",
            VERIFICATION_STATUSES,
        )
        require_enum(
            payload["release_status"], "PlanVersion.release_status", RELEASE_STATUSES
        )
        if payload["real_world_execution_allowed"] is not False:
            raise ContractValidationError(
                "PlanVersion.real_world_execution_allowed must be false"
            )
        expected = (
            stable_record_hash(plan_hash_projection(payload))
            if payload["schema_version"] == PLAN_VERSION_SCHEMA_VERSION_V2
            else stable_record_hash(
                payload, exclude=("plan_hash", "created_at", "updated_at")
            )
        )
        if payload["plan_hash"] != expected:
            raise ContractValidationError(
                "PlanVersion.plan_hash does not match content"
            )
        if payload["schema_version"] not in {
            PLAN_VERSION_SCHEMA_VERSION,
            PLAN_VERSION_SCHEMA_VERSION_V2,
        }:
            raise ContractValidationError("unsupported PlanVersion.schema_version")


__all__ = [
    "PLAN_VERSION_SCHEMA_VERSION",
    "PLAN_VERSION_SCHEMA_VERSION_V2",
    "PLANNING_MODES",
    "RELEASE_STATUSES",
    "VERIFICATION_STATUSES",
    "PlanVersion",
    "plan_hash_projection",
]
