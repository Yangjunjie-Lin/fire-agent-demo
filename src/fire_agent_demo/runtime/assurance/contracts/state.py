"""Versioned state snapshot and deterministic delta contracts."""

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
    require_text,
    require_utc,
    stable_record_hash,
    validate_common,
)


STATE_SNAPSHOT_SCHEMA_VERSION = "a-cham-state-snapshot-v1"
STATE_DELTA_SCHEMA_VERSION = "a-cham-state-delta-v1"
COMPLETENESS_STATUSES = frozenset({"COMPLETE", "PARTIAL", "INCOMPLETE"})


def _string_list(value: Any, field: str) -> list[str]:
    values = require_list(value, field)
    result = [require_text(item, f"{field}[]") for item in values]
    if len(result) != len(set(result)):
        raise ContractValidationError(f"{field} must contain unique IDs")
    return result


@dataclass(frozen=True, slots=True)
class StateSnapshot(StrictContractMixin):
    snapshot_id: str
    scene_id: str
    incident_id: str
    snapshot_version: int
    captured_at: str
    source_event_ids: list[str]
    entity_states: dict[str, dict[str, Any]]
    source_versions: dict[str, str]
    completeness_status: str
    confidence_summary: dict[str, Any]
    conflict_summary: dict[str, Any]
    freshness_summary: dict[str, Any]
    snapshot_hash: str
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
        validate_common(payload, name="StateSnapshot")
        for field in ("snapshot_id", "scene_id", "incident_id", "snapshot_hash"):
            require_text(payload[field], f"StateSnapshot.{field}")
        if (
            not isinstance(payload["snapshot_version"], int)
            or payload["snapshot_version"] < 1
        ):
            raise ContractValidationError(
                "StateSnapshot.snapshot_version must be positive"
            )
        require_utc(payload["captured_at"], "StateSnapshot.captured_at")
        _string_list(payload["source_event_ids"], "StateSnapshot.source_event_ids")
        states = require_dict(payload["entity_states"], "StateSnapshot.entity_states")
        for entity_id, state in states.items():
            require_text(entity_id, "StateSnapshot.entity_states key")
            require_dict(state, f"StateSnapshot.entity_states[{entity_id}]")
            canonical_json(state)
        versions = require_dict(
            payload["source_versions"], "StateSnapshot.source_versions"
        )
        for key, value in versions.items():
            require_text(key, "StateSnapshot.source_versions key")
            require_text(value, "StateSnapshot.source_versions value")
        require_enum(
            payload["completeness_status"],
            "StateSnapshot.completeness_status",
            COMPLETENESS_STATUSES,
        )
        for field in ("confidence_summary", "conflict_summary", "freshness_summary"):
            canonical_json(require_dict(payload[field], f"StateSnapshot.{field}"))
        expected = stable_record_hash(
            payload,
            exclude=("snapshot_hash", "created_at", "updated_at"),
        )
        if payload["snapshot_hash"] != expected:
            raise ContractValidationError(
                "StateSnapshot.snapshot_hash does not match content"
            )
        if payload["schema_version"] != STATE_SNAPSHOT_SCHEMA_VERSION:
            raise ContractValidationError("unsupported StateSnapshot.schema_version")


@dataclass(frozen=True, slots=True)
class StateDelta(StrictContractMixin):
    delta_id: str
    scene_id: str
    incident_id: str
    from_snapshot_id: str
    to_snapshot_id: str
    changed_entities: list[str]
    added_entities: list[str]
    removed_entities: list[str]
    changed_fields: dict[str, list[str]]
    trigger_event_ids: list[str]
    detected_at: str
    delta_hash: str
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
        validate_common(payload, name="StateDelta")
        for field in (
            "delta_id",
            "scene_id",
            "incident_id",
            "from_snapshot_id",
            "to_snapshot_id",
            "delta_hash",
        ):
            require_text(payload[field], f"StateDelta.{field}")
        if payload["from_snapshot_id"] == payload["to_snapshot_id"]:
            raise ContractValidationError("StateDelta snapshots must be different")
        for field in (
            "changed_entities",
            "added_entities",
            "removed_entities",
            "trigger_event_ids",
        ):
            _string_list(payload[field], f"StateDelta.{field}")
        changed_fields = require_dict(
            payload["changed_fields"], "StateDelta.changed_fields"
        )
        for entity_id, fields in changed_fields.items():
            require_text(entity_id, "StateDelta.changed_fields key")
            _string_list(fields, f"StateDelta.changed_fields[{entity_id}]")
        require_utc(payload["detected_at"], "StateDelta.detected_at")
        expected = stable_record_hash(
            payload,
            exclude=(
                "delta_hash",
                "delta_id",
                "detected_at",
                "created_at",
                "updated_at",
            ),
        )
        if payload["delta_hash"] != expected:
            raise ContractValidationError(
                "StateDelta.delta_hash does not match content"
            )
        if payload["schema_version"] != STATE_DELTA_SCHEMA_VERSION:
            raise ContractValidationError("unsupported StateDelta.schema_version")


__all__ = [
    "COMPLETENESS_STATUSES",
    "STATE_DELTA_SCHEMA_VERSION",
    "STATE_SNAPSHOT_SCHEMA_VERSION",
    "StateDelta",
    "StateSnapshot",
]
