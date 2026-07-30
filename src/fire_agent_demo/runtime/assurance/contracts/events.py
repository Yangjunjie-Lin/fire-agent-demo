"""State and assurance lifecycle event contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .common import (
    ContractValidationError,
    StrictContractMixin,
    canonical_json,
    require_dict,
    require_optional_text,
    require_probability,
    require_text,
    require_utc,
    validate_common,
)


STATE_EVENT_SCHEMA_VERSION = "a-cham-state-event-v1"
ASSURANCE_EVENT_SCHEMA_VERSION = "a-cham-assurance-event-v1"
ASSURANCE_EVENT_TYPES = frozenset(
    {
        "PLAN_VERSION_CREATED",
        "DEPENDENCY_RECORDED",
        "CERTIFICATE_ISSUED",
        "CERTIFICATE_REVOKED",
        "SNAPSHOT_CREATED",
        "DELTA_CREATED",
        "STATE_SNAPSHOT_LINKED",
        "PLAN_VERSION_COMPILED",
        "DEPENDENCY_COMPILATION_STARTED",
        "DEPENDENCY_COMPILATION_COMPLETED",
        "CERTIFICATE_COMPILATION_STARTED",
        "CERTIFICATE_INCOMPLETE",
        "CERTIFICATE_REJECTED",
        "CERTIFICATE_DEPENDENCY_LINKED",
        "INVALIDATION_RUN_STARTED",
        "EVENT_ADMITTED",
        "EVENT_REJECTED",
        "DEPENDENCY_INVALIDATED",
        "DEPENDENCY_MARKED_UNKNOWN",
        "DEPENDENCY_MARKED_CONFLICTED",
        "LOGICAL_GROUP_REEVALUATED",
        "OBLIGATION_INVALIDATED",
        "ACTION_AFFECTED",
        "PLAN_STEP_AFFECTED",
        "CERTIFICATE_PRESERVED",
        "CERTIFICATE_RECHECK_REQUIRED",
        "PLAN_RELEASE_REVOKED",
        "INVALIDATION_RUN_COMPLETED",
        "INVALIDATION_RUN_FAILED",
        "MODE_SELECTION_STARTED",
        "CUT_ANALYSIS_COMPLETED",
        "DOMINATOR_ANALYSIS_COMPLETED",
        "LOCAL_FEASIBILITY_ANALYZED",
        "HARD_INVARIANT_ANALYZED",
        "MODE_SELECTED_NO_OP",
        "MODE_SELECTED_LOCAL_REPAIR",
        "MODE_SELECTED_GLOBAL_REPLAN",
        "MODE_SELECTED_IMMEDIATE_SAFE_BLOCK",
        "MODE_SELECTION_FAILED",
        "MARP_COMPILATION_STARTED",
        "MARP_PROBLEM_COMPILED",
        "MARP_EXACT_SOLVER_STARTED",
        "MARP_EXACT_SOLVER_COMPLETED",
        "MARP_SCALABLE_SOLVER_STARTED",
        "MARP_CANDIDATE_GENERATED",
        "MARP_CANDIDATE_REJECTED",
        "MARP_CANDIDATE_VERIFIED",
        "MARP_NO_FEASIBLE_REPAIR",
        "MARP_FALLBACK_TRIGGERED",
        "LOCAL_REPAIR_PLAN_CREATED",
        "GLOBAL_REPLAN_PLAN_CREATED",
        "REPAIR_HITL_PENDING",
        "REPAIR_VERIFICATION_PENDING",
        "REPAIR_NOT_REQUIRED",
        "REPAIR_BLOCK_ONLY",
        "REPAIR_ACCEPTED",
        "REPAIR_FAILED",
        "NEW_PLAN_VERSION_CREATED",
        "NEW_ASSURANCE_CERTIFICATE_ISSUED",
        "SEMANTIC_DIFF_STARTED",
        "SEMANTIC_DIFF_COMPLETED",
        "REVERIFICATION_SCOPE_COMPUTED",
        "CERTIFICATE_REUSE_EVALUATED",
        "CERTIFICATE_REUSE_ALLOWED",
        "CERTIFICATE_REUSE_REJECTED",
        "VERIFICATION_CACHE_HIT",
        "VERIFICATION_CACHE_REJECTED",
        "VERIFICATION_CACHE_MISS",
        "SELECTIVE_REVERIFICATION_STARTED",
        "OBJECT_REVERIFIED",
        "FULL_REVERIFICATION_FALLBACK",
        "DERIVED_CERTIFICATE_ISSUED",
        "INCREMENTAL_FULL_EQUIVALENCE_CHECKED",
        "INCREMENTAL_FULL_MISMATCH_DETECTED",
        "SELECTIVE_REVERIFICATION_COMPLETED",
        "SELECTIVE_REVERIFICATION_FAILED",
    }
)


@dataclass(frozen=True, slots=True)
class StateEvent(StrictContractMixin):
    event_id: str
    scene_id: str
    incident_id: str
    entity_id: str
    event_type: str
    previous_state: dict[str, Any] | None
    new_state: dict[str, Any] | None
    payload: dict[str, Any]
    observed_at: str
    received_at: str
    source: str
    confidence: float
    source_version: str
    related_snapshot_id: str | None
    schema_version: str
    created_at: str
    updated_at: str
    provenance: dict[str, Any]
    metadata: dict[str, Any]

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        payload = self.to_dict()
        validate_common(payload, name="StateEvent")
        for field in (
            "event_id",
            "scene_id",
            "incident_id",
            "entity_id",
            "event_type",
            "source",
            "source_version",
        ):
            require_text(payload[field], f"StateEvent.{field}")
        for field in ("previous_state", "new_state"):
            if payload[field] is not None:
                canonical_json(require_dict(payload[field], f"StateEvent.{field}"))
        canonical_json(require_dict(payload["payload"], "StateEvent.payload"))
        require_utc(payload["observed_at"], "StateEvent.observed_at")
        require_utc(payload["received_at"], "StateEvent.received_at")
        require_probability(payload["confidence"], "StateEvent.confidence")
        require_optional_text(
            payload["related_snapshot_id"], "StateEvent.related_snapshot_id"
        )
        if payload["schema_version"] != STATE_EVENT_SCHEMA_VERSION:
            raise ContractValidationError("unsupported StateEvent.schema_version")

    @classmethod
    def from_legacy(
        cls,
        payload: dict[str, Any],
        *,
        scene_id: str = "LEGACY",
        incident_id: str = "LEGACY",
    ) -> "StateEvent":
        if not isinstance(payload, dict):
            raise ContractValidationError("legacy state event must be an object")
        legacy_id = require_text(str(payload.get("event_id") or ""), "legacy event_id")
        created = require_utc(payload.get("created_at"), "legacy created_at")
        previous = payload.get("previous_status")
        new = payload.get("new_status")
        return cls(
            event_id=f"LEGACY_STATE_EVENT_{legacy_id}",
            scene_id=scene_id,
            incident_id=incident_id,
            entity_id=require_text(payload.get("entity_id"), "legacy entity_id"),
            event_type=require_text(payload.get("event_type"), "legacy event_type"),
            previous_state=None if previous is None else {"status": previous},
            new_state=None if new is None else {"status": new},
            payload=dict(payload.get("payload") or {}),
            observed_at=created,
            received_at=created,
            source=require_text(
                payload.get("source") or "legacy_state_events", "legacy source"
            ),
            confidence=0.0,
            source_version="legacy",
            related_snapshot_id=None,
            schema_version=STATE_EVENT_SCHEMA_VERSION,
            created_at=created,
            updated_at=created,
            provenance={
                "legacy_event_id": legacy_id,
                "mapping": "lossless_available_fields_only",
            },
            metadata={},
        )


@dataclass(frozen=True, slots=True)
class AssuranceEvent(StrictContractMixin):
    assurance_event_id: str
    scene_id: str | None
    incident_id: str | None
    plan_id: str | None
    plan_version_id: str | None
    certificate_id: str | None
    dependency_id: str | None
    event_type: str
    event_payload: dict[str, Any]
    triggered_by: str
    occurred_at: str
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
        validate_common(payload, name="AssuranceEvent")
        require_text(payload["assurance_event_id"], "AssuranceEvent.assurance_event_id")
        for field in (
            "scene_id",
            "incident_id",
            "plan_id",
            "plan_version_id",
            "certificate_id",
            "dependency_id",
        ):
            require_optional_text(payload[field], f"AssuranceEvent.{field}")
        if payload["event_type"] not in ASSURANCE_EVENT_TYPES:
            raise ContractValidationError("unsupported AssuranceEvent.event_type")
        canonical_json(
            require_dict(payload["event_payload"], "AssuranceEvent.event_payload")
        )
        require_text(payload["triggered_by"], "AssuranceEvent.triggered_by")
        require_utc(payload["occurred_at"], "AssuranceEvent.occurred_at")
        if payload["schema_version"] != ASSURANCE_EVENT_SCHEMA_VERSION:
            raise ContractValidationError("unsupported AssuranceEvent.schema_version")


__all__ = [
    "ASSURANCE_EVENT_SCHEMA_VERSION",
    "ASSURANCE_EVENT_TYPES",
    "STATE_EVENT_SCHEMA_VERSION",
    "AssuranceEvent",
    "StateEvent",
]
