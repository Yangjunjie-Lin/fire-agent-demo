from __future__ import annotations

import pytest

from fire_agent_demo.runtime.assurance.adapters import (
    build_state_snapshot_from_current_state,
)
from fire_agent_demo.runtime.assurance.contracts import (
    ContractValidationError,
    StateEvent,
)


def test_snapshot_round_trip_and_deterministic_hash():
    kwargs = {
        "scene_id": "scene-1",
        "incident_id": "incident-1",
        "snapshot_version": 1,
        "captured_at": "2026-01-01T00:00:00Z",
    }
    left = build_state_snapshot_from_current_state(
        {"equipment": {"E2": {"status": "ok"}, "E1": {"status": "warn"}}}, **kwargs
    )
    right = build_state_snapshot_from_current_state(
        {"equipment": {"E1": {"status": "warn"}, "E2": {"status": "ok"}}}, **kwargs
    )
    assert left.snapshot_hash == right.snapshot_hash
    assert left.to_json() == right.to_json()
    assert left.__class__.from_dict(left.to_dict()) == left


def test_contract_rejects_unknown_enum_and_missing_field():
    snapshot = build_state_snapshot_from_current_state(
        {},
        scene_id="s",
        incident_id="i",
        snapshot_version=1,
        captured_at="2026-01-01T00:00:00Z",
    )
    invalid = snapshot.to_dict()
    invalid["completeness_status"] = "UNKNOWN_STATE"
    with pytest.raises(ContractValidationError):
        snapshot.__class__.from_dict(invalid)
    missing = snapshot.to_dict()
    del missing["snapshot_id"]
    with pytest.raises(ContractValidationError):
        snapshot.__class__.from_dict(missing)


def test_utc_and_unknown_conflict_are_structured():
    snapshot = build_state_snapshot_from_current_state(
        {"sensor": {"status": "unknown"}},
        scene_id="s",
        incident_id="i",
        snapshot_version=1,
        captured_at="2026-01-01T01:00:00+01:00",
        completeness_status="PARTIAL",
        conflict_summary={"sensor": "CONFLICTED"},
    )
    assert snapshot.captured_at == "2026-01-01T00:00:00+00:00"
    assert snapshot.completeness_status == "PARTIAL"
    assert snapshot.conflict_summary == {"sensor": "CONFLICTED"}


def test_legacy_state_event_mapping_is_explicit():
    event = StateEvent.from_legacy(
        {
            "event_id": 4,
            "entity_id": "E1",
            "event_type": "state_update",
            "previous_status": "ok",
            "new_status": "warn",
            "created_at": "2026-01-01T00:00:00Z",
        }
    )
    assert event.event_id == "LEGACY_STATE_EVENT_4"
    assert event.source_version == "legacy"
    assert event.previous_state == {"status": "ok"}
