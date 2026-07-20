from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.runtime.stages.context.state.runtime_state.database import (
    init_dynamic_state_db,
    update_latest_state,
    upsert_entity,
)
from fire_agent_demo.runtime.stages.context.state.runtime_state.schema import resolve_dynamic_state_db_path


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
    {
        "entity_id": "fire_response_team",
        "entity_type": "resource",
        "label": "Fire response team",
        "location": "Shopping mall A / command post",
        "criticality": "critical",
    },
    {
        "entity_id": "medical_team",
        "entity_type": "resource",
        "label": "Medical response team",
        "location": "Shopping mall A / 1F lobby",
        "criticality": "high",
    },
    {
        "entity_id": "evacuation_team",
        "entity_type": "resource",
        "label": "Evacuation support team",
        "location": "Shopping mall A / 2F-3F stairwell",
        "criticality": "high",
    },
    {
        "entity_id": "smoke_control_team",
        "entity_type": "resource",
        "label": "Smoke control team",
        "location": "Shopping mall A / mechanical room",
        "criticality": "high",
    },
    {
        "entity_id": "search_and_rescue_team",
        "entity_type": "resource",
        "label": "Search and rescue team",
        "location": "Shopping mall A / staging area",
        "criticality": "critical",
    },
    {
        "entity_id": "incident_commander",
        "entity_type": "resource",
        "label": "Incident commander",
        "location": "Shopping mall A / command post",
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
        _state(
            "fire_response_team",
            "notified",
            {
                "team_type": "fire_response",
                "personnel_count": 8,
                "eta_minutes": 4,
                "equipment": [
                    "hose_line",
                    "extinguishers",
                    "breathing_apparatus",
                ],
            },
            0.82,
            now,
            "Fire response team has been notified.",
        ),
        _state(
            "medical_team",
            "standby",
            {
                "team_type": "medical",
                "personnel_count": 4,
                "eta_minutes": 3,
                "current_location": "1F lobby",
                "capabilities": [
                    "triage",
                    "first_aid",
                    "oxygen_support",
                ],
            },
            0.8,
            now,
            "Medical team is on standby near the lobby.",
        ),
        _state(
            "evacuation_team",
            "standby",
            {
                "team_type": "evacuation",
                "personnel_count": 5,
                "assigned_area": "3F west",
                "capabilities": [
                    "crowd_control",
                    "route_guidance",
                ],
            },
            0.78,
            now,
            "Evacuation support team is staged near the affected floors.",
        ),
        _state(
            "smoke_control_team",
            "standby",
            {
                "team_type": "smoke_control",
                "personnel_count": 3,
                "assigned_systems": [
                    "smoke_exhaust_system",
                    "stairwell_pressurization",
                ],
                "capabilities": [
                    "fan_control",
                    "smoke_zone_isolation",
                ],
            },
            0.72,
            stale_observed_at,
            "Smoke control team status needs refresh.",
        ),
        _state(
            "search_and_rescue_team",
            "awaiting_scba_check",
            {
                "team_type": "search_and_rescue",
                "personnel_count": 6,
                "eta_minutes": 5,
                "scba_ready": False,
                "thermal_camera_ready": True,
                "capabilities": [
                    "search",
                    "rescue",
                    "smoke_entry",
                ],
            },
            0.75,
            stale_observed_at,
            "Search and rescue readiness requires SCBA confirmation.",
        ),
        _state(
            "incident_commander",
            "active",
            {
                "role": "incident_command",
                "command_post": "1F command post",
                "radio_channel": "demo-command-channel",
                "capabilities": [
                    "coordination",
                    "resource_assignment",
                    "human_authorization",
                ],
            },
            0.9,
            now,
            "Incident commander is active in the demo command post.",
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
