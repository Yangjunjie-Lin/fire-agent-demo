from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fire_agent_demo.dynamic_state.database import update_latest_state


def apply_fireground_update_scenario(
    db_path: str | Path | None,
    *,
    now: datetime | None = None,
) -> list[dict[str, str]]:
    now = now or datetime.now(timezone.utc)

    updates = [
        {
            "entity_id": "west_evacuation_route",
            "previous_hint": "available",
            "status": "blocked",
            "value": {"direction": "west", "blocked_reason": "smoke and crowding"},
            "confidence": 0.88,
            "notes": "Simulated update: west route is no longer usable.",
        },
        {
            "entity_id": "smoke_exhaust_system",
            "previous_hint": "unknown",
            "status": "operational",
            "value": {"mode": "manual_override", "fan_status": "running"},
            "confidence": 0.86,
            "notes": "Simulated update: smoke exhaust system is operational.",
        },
        {
            "entity_id": "sprinkler_system",
            "previous_hint": "unknown",
            "status": "failed",
            "value": {"coverage": "3F", "failure_reason": "low_pressure"},
            "confidence": 0.82,
            "notes": "Simulated update: sprinkler pressure is insufficient.",
        },
        {
            "entity_id": "occupant_zone_3F_east",
            "previous_hint": "possible",
            "status": "confirmed",
            "value": {"trapped_people_estimate": 2, "last_known_area": "3F east"},
            "confidence": 0.9,
            "notes": "Simulated update: two trapped occupants confirmed.",
        },
        {
            "entity_id": "3F_electrical_room",
            "previous_hint": "high_smoke",
            "status": "very_high_smoke",
            "value": {"smoke_level": "very_high", "temperature_c": 82},
            "confidence": 0.87,
            "notes": "Simulated update: smoke and temperature increased.",
        },
    ]

    applied: list[dict[str, str]] = []

    for update in updates:
        update_latest_state(
            db_path,
            update["entity_id"],
            update["status"],
            value=update["value"],
            confidence=update["confidence"],
            observed_at=now,
            source="demo_simulator",
            notes=update["notes"],
            event_type="simulated_update",
        )

        applied.append(
            {
                "entity_id": update["entity_id"],
                "previous_hint": update["previous_hint"],
                "new_status": update["status"],
            }
        )

    return applied
