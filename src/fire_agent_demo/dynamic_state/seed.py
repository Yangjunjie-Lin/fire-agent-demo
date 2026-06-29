from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.dynamic_state.database import (
    init_dynamic_state_db,
    update_latest_state,
    upsert_entity,
)
from fire_agent_demo.dynamic_state.schema import resolve_dynamic_state_db_path


DEFAULT_ENTITIES = [
    {
        "entity_id": "smoke_exhaust_system",
        "entity_type": "equipment",
        "label": "Smoke exhaust system",
        "location": "Shopping mall A / 3F",
        "criticality": "high",
    },
    {
        "entity_id": "sprinkler_system",
        "entity_type": "equipment",
        "label": "Sprinkler system",
        "location": "Shopping mall A / 3F",
        "criticality": "high",
    },
    {
        "entity_id": "fire_extinguishers",
        "entity_type": "equipment",
        "label": "Fire extinguishers",
        "location": "Shopping mall A / 3F",
        "criticality": "normal",
    },
    {
        "entity_id": "east_evacuation_route",
        "entity_type": "route",
        "label": "East evacuation route",
        "location": "Shopping mall A / 3F east",
        "criticality": "critical",
    },
    {
        "entity_id": "west_evacuation_route",
        "entity_type": "route",
        "label": "West evacuation route",
        "location": "Shopping mall A / 3F west",
        "criticality": "critical",
    },
    {
        "entity_id": "3F_electrical_room",
        "entity_type": "sensor",
        "label": "3F electrical room sensor cluster",
        "location": "Shopping mall A / 3F electrical room",
        "criticality": "critical",
    },
    {
        "entity_id": "occupant_zone_3F_east",
        "entity_type": "occupancy",
        "label": "3F east occupant zone",
        "location": "Shopping mall A / 3F east",
        "criticality": "critical",
    },
]


def _state(
    entity_id: str,
    status: str,
    value: dict[str, Any] | None,
    confidence: float,
    observed_at: datetime,
    notes: str,
) -> dict[str, Any]:
    return {
        "entity_id": entity_id,
        "status": status,
        "value": value,
        "confidence": confidence,
        "observed_at": observed_at,
        "notes": notes,
    }


def seed_dynamic_state_demo_db(
    db_path: str | Path | None = None,
    *,
    now: datetime | None = None,
) -> Path:
    path = resolve_dynamic_state_db_path(db_path)
    now = now or datetime.now(timezone.utc)
    stale_observed_at = now - timedelta(hours=2)

    init_dynamic_state_db(path)

    for entity in DEFAULT_ENTITIES:
        upsert_entity(path, **entity)

    states = [
        _state(
            "east_evacuation_route",
            "blocked",
            {"direction": "east", "blocked_reason": "debris"},
            0.9,
            now,
            "Incident parser confirms east route is blocked.",
        ),
        _state(
            "west_evacuation_route",
            "available",
            {"direction": "west"},
            0.65,
            stale_observed_at,
            "Initial mock state intentionally stale.",
        ),
        _state(
            "smoke_exhaust_system",
            "unknown",
            {"mode": "unknown"},
            0.5,
            stale_observed_at,
            "Initial mock equipment state intentionally stale.",
        ),
        _state(
            "sprinkler_system",
            "unknown",
            {"coverage": "3F"},
            0.5,
            stale_observed_at,
            "Initial mock equipment state intentionally stale.",
        ),
        _state(
            "fire_extinguishers",
            "available",
            {"checked_units": 6},
            0.6,
            stale_observed_at,
            "Initial mock equipment state intentionally stale.",
        ),
        _state(
            "occupant_zone_3F_east",
            "possible",
            {"trapped_people_estimate": None},
            0.7,
            now,
            "Possible trapped occupants from scenario text.",
        ),
        _state(
            "3F_electrical_room",
            "high_smoke",
            {"smoke_level": "high", "temperature_c": 68},
            0.6,
            stale_observed_at,
            "Initial sensor state intentionally stale.",
        ),
    ]

    for item in states:
        update_latest_state(
            path,
            item["entity_id"],
            item["status"],
            value=item["value"],
            confidence=item["confidence"],
            observed_at=item["observed_at"],
            source="demo_seed",
            notes=item["notes"],
            event_type="seed_state",
        )

    return path
