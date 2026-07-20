from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from fire_agent_demo.runtime.stages.context.state.runtime_state.database import get_latest_state
from fire_agent_demo.runtime.stages.context.state.runtime_state.schema import DEFAULT_DYNAMIC_STATE_DB_PATH


DEFAULT_TTL_SECONDS = {
    "equipment": 600,
    "route": 300,
    "sensor": 120,
    "resource": 300,
    "occupancy": 300,
}


def _state_response(
    *,
    tool: str,
    db_path: str | Path | None,
    entity_id: str,
    entity_type: str,
    max_age_seconds: int,
    now: datetime | None = None,
) -> dict[str, Any]:
    state = get_latest_state(
        db_path or DEFAULT_DYNAMIC_STATE_DB_PATH,
        entity_id,
        max_age_seconds=max_age_seconds,
        now=now,
    )

    actual_entity_type = state.get("entity_type")
    response_status = "ok"

    if state.get("reason") == "state_not_found":
        response_status = "not_found"
    elif actual_entity_type != entity_type:
        response_status = "type_mismatch"

    return {
        "tool": tool,
        "status": response_status,
        "entity_type": actual_entity_type or entity_type,
        "expected_entity_type": entity_type,
        "actual_entity_type": actual_entity_type,
        "entity_id": entity_id,
        "result": state,
    }


def get_equipment_status(
    entity_id: str,
    *,
    db_path: str | Path | None = None,
    max_age_seconds: int = DEFAULT_TTL_SECONDS["equipment"],
    now: datetime | None = None,
) -> dict[str, Any]:
    return _state_response(
        tool="get_equipment_status",
        db_path=db_path,
        entity_id=entity_id,
        entity_type="equipment",
        max_age_seconds=max_age_seconds,
        now=now,
    )


def get_route_status(
    route_id: str,
    *,
    db_path: str | Path | None = None,
    max_age_seconds: int = DEFAULT_TTL_SECONDS["route"],
    now: datetime | None = None,
) -> dict[str, Any]:
    return _state_response(
        tool="get_route_status",
        db_path=db_path,
        entity_id=route_id,
        entity_type="route",
        max_age_seconds=max_age_seconds,
        now=now,
    )


def get_sensor_status(
    sensor_id: str,
    *,
    db_path: str | Path | None = None,
    max_age_seconds: int = DEFAULT_TTL_SECONDS["sensor"],
    now: datetime | None = None,
) -> dict[str, Any]:
    return _state_response(
        tool="get_sensor_status",
        db_path=db_path,
        entity_id=sensor_id,
        entity_type="sensor",
        max_age_seconds=max_age_seconds,
        now=now,
    )


def get_occupancy_status(
    zone_id: str,
    *,
    db_path: str | Path | None = None,
    max_age_seconds: int = DEFAULT_TTL_SECONDS["occupancy"],
    now: datetime | None = None,
) -> dict[str, Any]:
    return _state_response(
        tool="get_occupancy_status",
        db_path=db_path,
        entity_id=zone_id,
        entity_type="occupancy",
        max_age_seconds=max_age_seconds,
        now=now,
    )


def get_resource_status(
    resource_id: str,
    *,
    db_path: str | Path | None = None,
    max_age_seconds: int = DEFAULT_TTL_SECONDS["resource"],
    now: datetime | None = None,
) -> dict[str, Any]:
    return _state_response(
        tool="get_resource_status",
        db_path=db_path,
        entity_id=resource_id,
        entity_type="resource",
        max_age_seconds=max_age_seconds,
        now=now,
    )
