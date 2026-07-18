from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fire_agent_demo.runtime.stages.context.state.runtime_state.database import update_latest_state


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
        {
            "entity_id": "medical_team",
            "previous_hint": "standby",
            "status": "dispatched",
            "value": {
                "team_type": "medical",
                "personnel_count": 4,
                "eta_minutes": 1,
                "current_location": "3F west stairwell",
                "capabilities": [
                    "triage",
                    "first_aid",
                    "oxygen_support",
                ],
            },
            "confidence": 0.9,
            "notes": "Simulated update: medical team dispatched closer to 3F.",
        },
        {
            "entity_id": "search_and_rescue_team",
            "previous_hint": "awaiting_scba_check",
            "status": "ready",
            "value": {
                "team_type": "search_and_rescue",
                "personnel_count": 6,
                "eta_minutes": 2,
                "scba_ready": True,
                "thermal_camera_ready": True,
                "capabilities": [
                    "search",
                    "rescue",
                    "smoke_entry",
                ],
            },
            "confidence": 0.9,
            "notes": "Simulated update: SAR team readiness confirmed.",
        },
        {
            "entity_id": "evacuation_team",
            "previous_hint": "standby",
            "status": "dispatched",
            "value": {
                "team_type": "evacuation",
                "personnel_count": 5,
                "assigned_area": "3F west",
                "current_location": "3F west stairwell",
                "capabilities": [
                    "crowd_control",
                    "route_guidance",
                ],
            },
            "confidence": 0.88,
            "notes": "Simulated update: evacuation team dispatched for blocked routes.",
        },
        {
            "entity_id": "fire_response_team",
            "previous_hint": "notified",
            "status": "on_scene",
            "value": {
                "team_type": "fire_response",
                "personnel_count": 8,
                "eta_minutes": 0,
                "current_location": "3F electrical room staging point",
                "equipment": [
                    "hose_line",
                    "extinguishers",
                    "breathing_apparatus",
                ],
            },
            "confidence": 0.92,
            "notes": "Simulated update: fire response team is on scene.",
        },
        {
            "entity_id": "smoke_control_team",
            "previous_hint": "standby",
            "status": "dispatched",
            "value": {
                "team_type": "smoke_control",
                "personnel_count": 3,
                "current_location": "3F mechanical control panel",
                "assigned_systems": [
                    "smoke_exhaust_system",
                    "stairwell_pressurization",
                ],
                "capabilities": [
                    "fan_control",
                    "smoke_zone_isolation",
                ],
            },
            "confidence": 0.84,
            "notes": "Simulated update: smoke control team dispatched to panel.",
        },
        {
            "entity_id": "incident_commander",
            "previous_hint": "active",
            "status": "coordinating",
            "value": {
                "role": "incident_command",
                "command_post": "1F command post",
                "radio_channel": "demo-command-channel",
                "active_assignments": [
                    "medical_team",
                    "search_and_rescue_team",
                    "evacuation_team",
                ],
                "capabilities": [
                    "coordination",
                    "resource_assignment",
                    "human_authorization",
                ],
            },
            "confidence": 0.92,
            "notes": "Simulated update: incident commander is coordinating resource assignments.",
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
