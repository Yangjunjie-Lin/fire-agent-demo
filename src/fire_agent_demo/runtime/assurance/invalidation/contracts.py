"""Strict serializable contracts for change admission and propagation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

from ..contracts.common import (
    ContractValidationError,
    canonical_json,
    parse_utc_iso,
    require_dict,
    require_enum,
    require_optional_text,
    require_probability,
    require_text,
    require_utc,
    stable_hash,
)
from ..graph import ACTAHGraph
from .enums import (
    AssuranceChangeEventType,
    CertificateDisposition,
    EventAdmissionStatus,
    PropagationStatus,
)


CHANGE_EVENT_SCHEMA_VERSION = "a-cham-assurance-change-event-v1"
ADMISSION_SCHEMA_VERSION = "a-cham-event-admission-v1"
DIRECT_INVALIDATION_SCHEMA_VERSION = "a-cham-direct-invalidation-v1"
LOGICAL_EVALUATION_SCHEMA_VERSION = "a-cham-logical-evaluation-v1"
PROPAGATION_RESULT_SCHEMA_VERSION = "a-cham-invalidation-result-v1"
INVALIDATION_RUN_SCHEMA_VERSION = "a-cham-invalidation-run-v1"
OBJECT_CHANGE_SCHEMA_VERSION = "a-cham-invalidation-object-change-v1"
REVOCATION_RECORD_SCHEMA_VERSION = "a-cham-certificate-revocation-v1"


SUBJECT_TYPES = frozenset(
    {
        "DYNAMIC_STATE",
        "RULE",
        "EVIDENCE",
        "HUMAN_CONFIRMATION",
        "RESOURCE_VERSION",
        "PRECONDITION",
        "SAFETY_OBLIGATION",
        "RELEASE_OBLIGATION",
    }
)
ASSURANCE_STATUSES = frozenset({"VALID", "INVALID", "UNKNOWN", "CONFLICTED"})


def _tuple_text(values: Any, field: str) -> tuple[str, ...]:
    if not isinstance(values, (list, tuple)):
        raise ContractValidationError(f"{field} must be a list or tuple")
    result = tuple(require_text(item, f"{field}[]") for item in values)
    if len(result) != len(set(result)):
        raise ContractValidationError(f"{field} must contain unique values")
    return result


def _optional_status(value: str | None, field: str) -> None:
    if value is not None:
        require_enum(value, field, ASSURANCE_STATUSES)


def change_event_identity(payload: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "event_type": payload.get("event_type"),
        "scene_id": payload.get("scene_id"),
        "incident_id": payload.get("incident_id"),
        "plan_id": payload.get("plan_id"),
        "plan_version_id": payload.get("plan_version_id"),
        "subject_type": payload.get("subject_type"),
        "subject_id": payload.get("subject_id"),
        "subject_version_before": payload.get("subject_version_before"),
        "subject_version_after": payload.get("subject_version_after"),
        "previous_status": payload.get("previous_status"),
        "new_status": payload.get("new_status"),
        "snapshot_id_before": payload.get("snapshot_id_before"),
        "snapshot_id_after": payload.get("snapshot_id_after"),
        "observed_at": payload.get("observed_at"),
        "effective_at": payload.get("effective_at"),
        "source": payload.get("source"),
        "authority_level": payload.get("authority_level"),
        "payload": payload.get("payload"),
    }


def stable_change_event_id(payload: Mapping[str, Any]) -> str:
    return f"ACHANGE_{stable_hash(change_event_identity(payload))[:24].upper()}"


@dataclass(frozen=True, slots=True)
class AssuranceChangeEvent:
    event_id: str
    event_type: str
    scene_id: str
    incident_id: str
    plan_id: str | None
    plan_version_id: str | None
    subject_type: str
    subject_id: str
    subject_version_before: str | None
    subject_version_after: str | None
    previous_status: str | None
    new_status: str | None
    snapshot_id_before: str | None
    snapshot_id_after: str | None
    observed_at: str
    received_at: str
    effective_at: str
    source: str
    authority_level: str
    confidence: float | None
    payload: dict[str, Any]
    provenance: dict[str, Any]
    schema_version: str
    created_at: str

    def __post_init__(self) -> None:
        require_text(self.event_id, "event_id")
        require_enum(
            self.event_type,
            "event_type",
            {item.value for item in AssuranceChangeEventType},
        )
        require_text(self.scene_id, "scene_id")
        require_text(self.incident_id, "incident_id")
        require_optional_text(self.plan_id, "plan_id")
        require_optional_text(self.plan_version_id, "plan_version_id")
        require_enum(self.subject_type, "subject_type", SUBJECT_TYPES)
        require_text(self.subject_id, "subject_id")
        for field in (
            "subject_version_before",
            "subject_version_after",
            "snapshot_id_before",
            "snapshot_id_after",
        ):
            require_optional_text(getattr(self, field), field)
        _optional_status(self.previous_status, "previous_status")
        _optional_status(self.new_status, "new_status")
        for field in ("observed_at", "received_at", "effective_at", "created_at"):
            require_utc(getattr(self, field), field)
        if parse_utc_iso(self.observed_at) > parse_utc_iso(self.received_at):
            raise ContractValidationError("observed_at cannot follow received_at")
        require_text(self.source, "source")
        require_text(self.authority_level, "authority_level")
        if self.confidence is not None:
            require_probability(self.confidence, "confidence")
        canonical_json(require_dict(self.payload, "payload"))
        canonical_json(require_dict(self.provenance, "provenance"))
        if self.schema_version != CHANGE_EVENT_SCHEMA_VERSION:
            raise ContractValidationError("unsupported AssuranceChangeEvent schema")
        if self.event_id != stable_change_event_id(self.to_dict()):
            raise ContractValidationError("AssuranceChangeEvent.event_id mismatch")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return canonical_json(self.to_dict())

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AssuranceChangeEvent":
        expected = set(cls.__dataclass_fields__)
        if set(payload) != expected:
            raise ContractValidationError(
                f"AssuranceChangeEvent fields mismatch: {sorted(set(payload) ^ expected)}"
            )
        return cls(**dict(payload))

    @classmethod
    def from_json(cls, value: str) -> "AssuranceChangeEvent":
        import json

        payload = json.loads(value)
        if not isinstance(payload, dict):
            raise ContractValidationError("AssuranceChangeEvent JSON must be an object")
        return cls.from_dict(payload)

    def event_hash(self) -> str:
        return stable_hash(self.to_dict())


@dataclass(frozen=True, slots=True)
class EventAdmissionResult:
    event_id: str
    status: str
    reason_codes: tuple[str, ...]
    warnings: tuple[str, ...]
    matched_subject_node_ids: tuple[str, ...]
    checked_at: str
    schema_version: str = ADMISSION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        require_enum(
            self.status, "status", {item.value for item in EventAdmissionStatus}
        )
        _tuple_text(self.reason_codes, "reason_codes")
        _tuple_text(self.warnings, "warnings")
        _tuple_text(self.matched_subject_node_ids, "matched_subject_node_ids")
        require_utc(self.checked_at, "checked_at")

    @property
    def admitted(self) -> bool:
        return self.status == EventAdmissionStatus.ADMITTED.value

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class DirectInvalidationResult:
    event_id: str
    matched_dependency_ids: tuple[str, ...]
    matched_node_ids: tuple[str, ...]
    matched_hyperedge_ids: tuple[str, ...]
    new_status_by_object: dict[str, str]
    unmatched_reason: str | None
    ambiguous_matches: tuple[str, ...]
    hard_block_matches: tuple[str, ...]
    critical_matches: tuple[str, ...]
    warnings: tuple[str, ...]
    errors: tuple[str, ...]
    schema_version: str = DIRECT_INVALIDATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for value in self.new_status_by_object.values():
            require_enum(value, "new_status_by_object", ASSURANCE_STATUSES)
        for field in (
            "matched_dependency_ids",
            "matched_node_ids",
            "matched_hyperedge_ids",
            "ambiguous_matches",
            "hard_block_matches",
            "critical_matches",
            "warnings",
            "errors",
        ):
            _tuple_text(getattr(self, field), field)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class LogicalEvaluationResult:
    logical_group_id: str | None
    logical_operator: str
    status: str
    member_statuses: dict[str, str]
    decisive_members: tuple[str, ...]
    remaining_valid_alternatives: tuple[str, ...]
    failed_required_members: tuple[str, ...]
    threshold_value: Any
    threshold_result: bool | None
    reason_codes: tuple[str, ...]
    schema_version: str = LOGICAL_EVALUATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        require_enum(self.status, "status", ASSURANCE_STATUSES)
        for value in self.member_statuses.values():
            require_enum(value, "member_status", ASSURANCE_STATUSES)
        canonical_json(self.threshold_value)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ObjectStatusChange:
    object_id: str
    object_type: str
    previous_status: str
    new_status: str
    trigger_id: str
    parent_cause_ids: tuple[str, ...]
    logical_rule: str
    authority_level: str
    occurred_at: str
    reason_code: str

    def __post_init__(self) -> None:
        require_text(self.object_id, "object_id")
        require_text(self.object_type, "object_type")
        require_enum(self.previous_status, "previous_status", ASSURANCE_STATUSES)
        require_enum(self.new_status, "new_status", ASSURANCE_STATUSES)
        _tuple_text(self.parent_cause_ids, "parent_cause_ids")
        require_utc(self.occurred_at, "occurred_at")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class PropagationTraceEntry:
    sequence: int
    object_id: str
    object_type: str
    previous_status: str
    new_status: str
    trigger: str
    parent_causes: tuple[str, ...]
    logical_rule: str
    authority: str
    occurred_at: str
    reason_code: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class InvalidationPropagationResult:
    propagation_run_id: str
    event: AssuranceChangeEvent
    admission_result: EventAdmissionResult
    direct_invalidation_result: DirectInvalidationResult
    object_status_changes: tuple[ObjectStatusChange, ...]
    invalidated_dependency_ids: tuple[str, ...]
    unknown_dependency_ids: tuple[str, ...]
    conflicted_dependency_ids: tuple[str, ...]
    invalidated_logical_group_ids: tuple[str, ...]
    invalidated_obligation_ids: tuple[str, ...]
    unknown_obligation_ids: tuple[str, ...]
    conflicted_obligation_ids: tuple[str, ...]
    affected_action_ids: tuple[str, ...]
    invalidated_action_ids: tuple[str, ...]
    unknown_action_ids: tuple[str, ...]
    conflicted_action_ids: tuple[str, ...]
    affected_plan_step_ids: tuple[str, ...]
    affected_downstream_step_ids: tuple[str, ...]
    unaffected_plan_step_ids: tuple[str, ...]
    completed_plan_step_ids: tuple[str, ...]
    currently_executing_plan_step_ids: tuple[str, ...]
    future_plan_step_ids: tuple[str, ...]
    revoked_certificate_ids: tuple[str, ...]
    preservable_certificate_ids: tuple[str, ...]
    recheck_required_certificate_ids: tuple[str, ...]
    already_revoked_certificate_ids: tuple[str, ...]
    incomplete_certificate_ids: tuple[str, ...]
    certificate_dispositions: dict[str, str]
    plan_release_eligibility_before: bool
    plan_release_eligibility_after: bool
    release_eligibility_changed: bool
    hard_block_detected: bool
    critical_assurance_lost: bool
    dependency_completeness_assumption_satisfied: bool
    theorem_preconditions_satisfied: bool
    unresolved_unknowns: tuple[str, ...]
    unresolved_conflicts: tuple[str, ...]
    propagation_trace: tuple[PropagationTraceEntry, ...]
    reason_codes: tuple[str, ...]
    warnings: tuple[str, ...]
    errors: tuple[str, ...]
    graph_fingerprint_before: str
    graph_fingerprint_after: str
    visited_node_ids: tuple[str, ...]
    visited_edge_ids: tuple[str, ...]
    latency_ms: float
    propagation_hash: str
    status: str
    graph_after: ACTAHGraph
    schema_version: str = PROPAGATION_RESULT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        require_enum(self.status, "status", {item.value for item in PropagationStatus})
        for value in self.certificate_dispositions.values():
            require_enum(
                value,
                "certificate_disposition",
                {item.value for item in CertificateDisposition},
            )
        if self.graph_fingerprint_after != self.graph_after.fingerprint():
            raise ContractValidationError("graph_fingerprint_after mismatch")
        if self.real_world_execution_allowed:
            raise ContractValidationError("invalidation cannot authorize execution")

    @property
    def real_world_execution_allowed(self) -> bool:
        return False

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("latency_ms")
        payload.pop("propagation_hash")
        payload.pop("graph_after")
        payload["event"] = self.event.to_dict()
        payload["admission_result"] = self.admission_result.to_dict()
        payload["direct_invalidation_result"] = (
            self.direct_invalidation_result.to_dict()
        )
        payload["object_status_changes"] = [
            item.to_dict() for item in self.object_status_changes
        ]
        payload["propagation_trace"] = [
            item.to_dict() for item in self.propagation_trace
        ]
        return payload

    def to_dict(self, *, include_graph: bool = False) -> dict[str, Any]:
        payload = self.semantic_dict()
        payload["latency_ms"] = self.latency_ms
        payload["propagation_hash"] = self.propagation_hash
        if include_graph:
            payload["graph_after"] = self.graph_after.to_dict()
        return payload

    @classmethod
    def from_dict(
        cls, payload: Mapping[str, Any], *, graph_after: ACTAHGraph | None = None
    ) -> "InvalidationPropagationResult":
        data = dict(payload)
        graph_payload = data.pop("graph_after", None)
        if graph_after is None:
            if not isinstance(graph_payload, Mapping):
                raise ContractValidationError(
                    "graph_after is required to restore propagation result"
                )
            graph_after = ACTAHGraph.from_dict(graph_payload)
        data["graph_after"] = graph_after
        data["event"] = AssuranceChangeEvent.from_dict(data["event"])

        admission = dict(data["admission_result"])
        for field in ("reason_codes", "warnings", "matched_subject_node_ids"):
            admission[field] = tuple(admission[field])
        data["admission_result"] = EventAdmissionResult(**admission)

        direct = dict(data["direct_invalidation_result"])
        for field in (
            "matched_dependency_ids",
            "matched_node_ids",
            "matched_hyperedge_ids",
            "ambiguous_matches",
            "hard_block_matches",
            "critical_matches",
            "warnings",
            "errors",
        ):
            direct[field] = tuple(direct[field])
        data["direct_invalidation_result"] = DirectInvalidationResult(**direct)

        changes = []
        for item in data["object_status_changes"]:
            change = dict(item)
            change["parent_cause_ids"] = tuple(change["parent_cause_ids"])
            changes.append(ObjectStatusChange(**change))
        data["object_status_changes"] = tuple(changes)

        trace = []
        for item in data["propagation_trace"]:
            entry = dict(item)
            entry["parent_causes"] = tuple(entry["parent_causes"])
            trace.append(PropagationTraceEntry(**entry))
        data["propagation_trace"] = tuple(trace)

        nested_fields = {
            "event",
            "admission_result",
            "direct_invalidation_result",
            "object_status_changes",
            "propagation_trace",
            "graph_after",
        }
        for field, value in tuple(data.items()):
            if field not in nested_fields and isinstance(value, list):
                data[field] = tuple(value)
        return cls(**data)


@dataclass(frozen=True, slots=True)
class InvalidationRunRecord:
    propagation_run_id: str
    event_id: str
    event_type: str
    subject_type: str
    subject_id: str
    plan_version_id: str
    graph_id_before: str
    graph_id_after: str
    graph_fingerprint_before: str
    graph_fingerprint_after: str
    dependency_compilation_hash: str
    engine_name: str
    engine_version: str
    config_hash: str
    event_payload: dict[str, Any]
    result_payload: dict[str, Any]
    release_before: bool
    release_after: bool
    propagation_hash: str
    status: str
    created_at: str
    schema_version: str = INVALIDATION_RUN_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field in (
            "propagation_run_id",
            "event_id",
            "event_type",
            "subject_type",
            "subject_id",
            "plan_version_id",
            "graph_id_before",
            "graph_id_after",
            "graph_fingerprint_before",
            "graph_fingerprint_after",
            "dependency_compilation_hash",
            "engine_name",
            "engine_version",
            "config_hash",
            "propagation_hash",
            "status",
        ):
            require_text(getattr(self, field), field)
        canonical_json(self.event_payload)
        canonical_json(self.result_payload)
        require_utc(self.created_at, "created_at")


@dataclass(frozen=True, slots=True)
class InvalidationObjectChangeRecord:
    change_id: str
    propagation_run_id: str
    object_id: str
    object_type: str
    previous_status: str
    new_status: str
    reason_code: str
    parent_cause_ids: tuple[str, ...]
    payload: dict[str, Any]
    created_at: str
    schema_version: str = OBJECT_CHANGE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _optional_status(self.previous_status, "previous_status")
        _optional_status(self.new_status, "new_status")
        _tuple_text(self.parent_cause_ids, "parent_cause_ids")
        canonical_json(self.payload)
        require_utc(self.created_at, "created_at")


@dataclass(frozen=True, slots=True)
class CertificateRevocationRecord:
    revocation_id: str
    propagation_run_id: str
    certificate_id: str
    event_id: str
    reason_codes: tuple[str, ...]
    revoked_at: str
    previous_release_eligibility: str
    schema_version: str = REVOCATION_RECORD_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _tuple_text(self.reason_codes, "reason_codes")
        require_utc(self.revoked_at, "revoked_at")


__all__ = [
    "ADMISSION_SCHEMA_VERSION",
    "ASSURANCE_STATUSES",
    "CHANGE_EVENT_SCHEMA_VERSION",
    "CertificateRevocationRecord",
    "DirectInvalidationResult",
    "EventAdmissionResult",
    "InvalidationObjectChangeRecord",
    "InvalidationPropagationResult",
    "InvalidationRunRecord",
    "LogicalEvaluationResult",
    "ObjectStatusChange",
    "PropagationTraceEntry",
    "AssuranceChangeEvent",
    "change_event_identity",
    "stable_change_event_id",
]
