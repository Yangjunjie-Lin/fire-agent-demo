"""Construct canonical change events and adapt existing StateEvent records."""

from __future__ import annotations

from typing import Any, Mapping

from ..contracts import StateEvent
from ..contracts.common import utc_iso
from .contracts import (
    CHANGE_EVENT_SCHEMA_VERSION,
    AssuranceChangeEvent,
    stable_change_event_id,
)


def build_change_event(
    *,
    event_type: str,
    scene_id: str,
    incident_id: str,
    subject_type: str,
    subject_id: str,
    subject_version_before: str | None,
    subject_version_after: str | None,
    observed_at: Any,
    received_at: Any,
    effective_at: Any,
    source: str,
    authority_level: str,
    plan_id: str | None = None,
    plan_version_id: str | None = None,
    previous_status: str | None = None,
    new_status: str | None = None,
    snapshot_id_before: str | None = None,
    snapshot_id_after: str | None = None,
    confidence: float | None = None,
    payload: Mapping[str, Any] | None = None,
    provenance: Mapping[str, Any] | None = None,
    created_at: Any | None = None,
) -> AssuranceChangeEvent:
    body = {
        "event_id": "PENDING",
        "event_type": event_type,
        "scene_id": scene_id,
        "incident_id": incident_id,
        "plan_id": plan_id,
        "plan_version_id": plan_version_id,
        "subject_type": subject_type,
        "subject_id": subject_id,
        "subject_version_before": subject_version_before,
        "subject_version_after": subject_version_after,
        "previous_status": previous_status,
        "new_status": new_status,
        "snapshot_id_before": snapshot_id_before,
        "snapshot_id_after": snapshot_id_after,
        "observed_at": utc_iso(observed_at),
        "received_at": utc_iso(received_at),
        "effective_at": utc_iso(effective_at),
        "source": source,
        "authority_level": authority_level,
        "confidence": confidence,
        "payload": dict(payload or {}),
        "provenance": dict(provenance or {}),
        "schema_version": CHANGE_EVENT_SCHEMA_VERSION,
        "created_at": utc_iso(created_at if created_at is not None else received_at),
    }
    body["event_id"] = stable_change_event_id(body)
    return AssuranceChangeEvent(**body)


STATE_EVENT_TYPE_MAP = {
    "STATE_CHANGED": "STATE_CHANGED",
    "STATE_UPDATE": "STATE_CHANGED",
    "STATE_EXPIRED": "STATE_EXPIRED",
    "SENSOR_CONFLICT": "SENSOR_CONFLICT",
    "STATE_CONFLICT": "SENSOR_CONFLICT",
}


def change_event_from_state_event(
    event: StateEvent,
    *,
    event_type: str | None = None,
    authority_level: str = "STATE_SOURCE",
    plan_id: str | None = None,
    plan_version_id: str | None = None,
) -> AssuranceChangeEvent:
    normalized_type = event_type or STATE_EVENT_TYPE_MAP.get(event.event_type.upper())
    if normalized_type is None:
        raise ValueError("StateEvent does not map to a frozen change event type")
    previous_status = (event.previous_state or {}).get("assurance_status")
    new_status = (event.new_state or {}).get("assurance_status")
    return build_change_event(
        event_type=normalized_type,
        scene_id=event.scene_id,
        incident_id=event.incident_id,
        plan_id=plan_id,
        plan_version_id=plan_version_id,
        subject_type="DYNAMIC_STATE",
        subject_id=event.entity_id,
        subject_version_before=str(
            event.payload.get("source_version_before") or event.source_version
        ),
        subject_version_after=event.source_version,
        previous_status=previous_status,
        new_status=new_status,
        snapshot_id_before=event.related_snapshot_id,
        snapshot_id_after=event.related_snapshot_id,
        observed_at=event.observed_at,
        received_at=event.received_at,
        effective_at=event.observed_at,
        source=event.source,
        authority_level=authority_level,
        confidence=event.confidence,
        payload={
            **event.payload,
            "previous_state": event.previous_state,
            "new_state": event.new_state,
            "state_event_id": event.event_id,
        },
        provenance={**event.provenance, "adapted_from": "StateEvent"},
        created_at=event.created_at,
    )


__all__ = [
    "STATE_EVENT_TYPE_MAP",
    "build_change_event",
    "change_event_from_state_event",
]
