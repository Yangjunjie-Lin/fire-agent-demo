"""StateSnapshot projection helpers without state inference."""

from __future__ import annotations

from typing import Any, Mapping

from ...contracts import StateSnapshot


def _walk(value: Any):
    if isinstance(value, Mapping):
        yield value
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


def state_payload_for_source(
    snapshot: StateSnapshot | None, source_id: str
) -> dict[str, Any]:
    """Return an explicitly matching state fragment, or only snapshot lineage."""
    if snapshot is None:
        return {"snapshot_present": False, "matched_state": None}
    match = None
    for item in _walk(snapshot.entity_states):
        identifiers = {
            str(item.get(key))
            for key in (
                "state_id",
                "entity_id",
                "route_id",
                "equipment_id",
                "resource_id",
                "sensor_id",
            )
            if item.get(key) is not None
        }
        if source_id in identifiers:
            match = dict(item)
            break
    return {
        "snapshot_present": True,
        "snapshot_id": snapshot.snapshot_id,
        "snapshot_hash": snapshot.snapshot_hash,
        "snapshot_completeness_status": snapshot.completeness_status,
        "matched_state": match,
    }


__all__ = ["state_payload_for_source"]
