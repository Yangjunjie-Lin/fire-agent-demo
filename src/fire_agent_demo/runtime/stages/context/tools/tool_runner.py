from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from fire_agent_demo.runtime.stages.context.state.runtime_state.database import list_latest_states
from fire_agent_demo.runtime.stages.context.state.runtime_state.schema import DEFAULT_DYNAMIC_STATE_DB_PATH
from fire_agent_demo.runtime.stages.context.state.runtime_state.reconciliation import resolve_dynamic_conflict
from fire_agent_demo.runtime.stages.context.state.runtime_state.temporal import (
    InMemoryObservationStore,
    adapt_snapshot_to_observations,
    materialize_current_state,
    materialized_state_to_snapshot,
    parse_timestamp,
    temporal_resource_health,
)
from fire_agent_demo.shared.paths import PROCESSED_DATA_DIR, REPO_ROOT
from fire_agent_demo.runtime.stages.context.tools.dynamic_kg import build_dynamic_kg_update


DEFAULT_DYNAMIC_STATE_DIR = PROCESSED_DATA_DIR / "4C_dynamic_tools"
DEFAULT_DYNAMIC_STATE_BACKEND = "mock"
SQLITE_DYNAMIC_STATE_BACKEND = "sqlite"


def _repo_relative(path: Path | str | None) -> str | None:
    if path is None:
        return None
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()

DYNAMIC_STATE_FILE_CANDIDATES = (
    "mock_dynamic_state.json",
    "dynamic_state.json",
    "site_state.json",
)

DEFAULT_TTL_SECONDS = {
    "route": 300,
    "sensor": 120,
    "equipment": 600,
    "resource": 300,
    "occupancy": 300,
}

ENTITY_TYPE_TO_STATE_SECTION = {
    "route": "routes",
    "sensor": "sensors",
    "equipment": "equipment",
    "resource": "resources",
    "occupancy": "occupancy",
}

RESOURCE_STATUS_SIGNALS = {
    "fire_response_team": {
        "notified": "fire_response_notified",
        "dispatched": "fire_response_dispatched",
        "on_scene": "fire_response_on_scene",
    },
    "medical_team": {
        "standby": "medical_team_standby",
        "standby_required": "medical_team_standby_required",
        "dispatched": "medical_team_dispatched",
        "on_scene": "medical_team_on_scene",
        "unavailable": "medical_team_unavailable",
    },
    "evacuation_team": {
        "dispatch_required": "evacuation_team_dispatch_required",
        "dispatched": "evacuation_team_dispatched",
        "blocked_route_support_required": "evacuation_team_blocked_route_support_required",
    },
    "search_and_rescue_team": {
        "awaiting_scba_check": "sar_team_awaiting_scba_check",
        "ready": "sar_team_ready",
        "dispatched": "sar_team_dispatched",
        "unavailable": "sar_team_unavailable",
    },
    "smoke_control_team": {
        "check_required": "smoke_control_check_required",
        "dispatched": "smoke_control_team_dispatched",
    },
    "incident_commander": {
        "active": "incident_commander_active",
        "coordinating": "incident_commander_coordinating",
    },
}


def current_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_timestamp(value: str | None) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None

    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def find_dynamic_state_file(state_dir: str | Path) -> Path | None:
    state_dir = Path(state_dir)

    for filename in DYNAMIC_STATE_FILE_CANDIDATES:
        path = state_dir / filename
        if path.exists():
            return path

    return None


def load_dynamic_state(
    state_dir: str | Path = DEFAULT_DYNAMIC_STATE_DIR,
) -> dict[str, Any]:
    state_file = find_dynamic_state_file(state_dir)

    if state_file is None:
        return {
            "snapshot_id": "default_empty_state",
            "routes": {},
            "sensors": {},
            "equipment": {},
            "resources": {},
            "occupancy": {},
            "_source_file": None,
        }

    with state_file.open("r", encoding="utf-8") as file:
        state = json.load(file)

    if not isinstance(state, dict):
        return {
            "snapshot_id": "invalid_state",
            "routes": {},
            "sensors": {},
            "equipment": {},
            "resources": {},
            "occupancy": {},
            "_source_file": _repo_relative(state_file),
        }

    state["_source_file"] = _repo_relative(state_file)

    for section in ("routes", "sensors", "equipment", "resources", "occupancy"):
        if not isinstance(state.get(section), dict):
            state[section] = {}

    return state


def _db_state_to_tool_state(state: dict[str, Any]) -> dict[str, Any]:
    value = state.get("value")
    if not isinstance(value, dict):
        value = {}

    entity_id = str(state.get("entity_id") or "unknown_entity")
    entity_type = state.get("entity_type")
    item = dict(value)

    item.setdefault("entity_id", entity_id)

    if entity_type == "route":
        item.setdefault("route_id", entity_id)
        item.setdefault("route_type", "evacuation_route")
        if state.get("status") != "blocked":
            item.setdefault("blocked_reason", None)
    elif entity_type == "sensor":
        item.setdefault("sensor_id", entity_id)
        item.setdefault("sensor_status", "reported")
    elif entity_type == "equipment":
        item.setdefault("equipment_id", entity_id)
    elif entity_type == "resource":
        item.setdefault("resource_id", entity_id)
    elif entity_type == "occupancy":
        item.setdefault("zone_id", entity_id)

    item.update(
        {
            "status": state.get("status", "unknown"),
            "label": state.get("label"),
            "location": state.get("location"),
            "criticality": state.get("criticality"),
            "source": "sqlite_dynamic_state",
            "state_source": state.get("source"),
            "confidence": state.get("confidence", 0.0),
            "observed_at": state.get("observed_at"),
            "updated_at": state.get("observed_at") or state.get("updated_at"),
            "db_updated_at": state.get("updated_at"),
            "ttl_seconds": state.get("max_age_seconds"),
            "age_seconds": state.get("age_seconds"),
            "freshness": state.get("freshness"),
            "is_stale": state.get("is_stale", True),
            "notes": state.get("notes"),
        }
    )

    return item


def load_dynamic_state_from_db(
    db_path: str | Path | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    path = Path(db_path) if db_path is not None else DEFAULT_DYNAMIC_STATE_DB_PATH
    state: dict[str, Any] = {
        "snapshot_id": f"sqlite_dynamic_state:{path.name}",
        "routes": {},
        "sensors": {},
        "equipment": {},
        "resources": {},
        "occupancy": {},
        "_source_file": _repo_relative(path),
        "_source_backend": SQLITE_DYNAMIC_STATE_BACKEND,
    }

    for entity_type, section in ENTITY_TYPE_TO_STATE_SECTION.items():
        max_age_seconds = DEFAULT_TTL_SECONDS.get(entity_type, DEFAULT_TTL_SECONDS["route"])
        latest_states = list_latest_states(
            path,
            max_age_seconds=max_age_seconds,
            entity_type=entity_type,
            now=now,
        )

        section_payload = state[section]
        if not isinstance(section_payload, dict):
            continue

        for latest_state in latest_states:
            entity_id = latest_state.get("entity_id")
            if entity_id:
                section_payload[str(entity_id)] = _db_state_to_tool_state(latest_state)

    return state


def normalize_dynamic_state_item(
    item: dict[str, Any],
    section: str,
    *,
    entity_id: str | None = None,
) -> dict[str, Any]:
    """Normalize benchmark snapshot items that use ``value`` instead of ``status``."""

    normalized = dict(item)
    value = normalized.get("value")

    if section == "routes":
        if not normalized.get("status") and isinstance(value, str):
            normalized["status"] = value
    elif section == "equipment":
        if not normalized.get("status") and isinstance(value, str):
            normalized["status"] = value
    elif section == "sensors":
        if isinstance(value, str) and value in {"high", "medium", "low", "unknown"}:
            normalized.setdefault("smoke_level", value)
            if value == "high":
                normalized.setdefault("smoke_density", "high")
        elif isinstance(value, dict):
            smoke_level = value.get("smoke_level")
            if smoke_level:
                normalized.setdefault("smoke_level", smoke_level)
        entity_key = str(entity_id or normalized.get("sensor_id") or "").lower()
        if entity_key and "smoke" in entity_key and isinstance(value, str):
            normalized.setdefault("smoke_level", value)
    elif section in {"resources", "occupancy"}:
        if not normalized.get("status") and isinstance(value, str):
            normalized["status"] = value

    if normalized.get("is_stale") is False and not normalized.get("updated_at"):
        normalized["updated_at"] = current_timestamp()
        normalized.setdefault(
            "ttl_seconds",
            DEFAULT_TTL_SECONDS.get(section.rstrip("s"), DEFAULT_TTL_SECONDS["route"]),
        )

    return normalized


def normalize_in_memory_dynamic_state(state: dict[str, Any]) -> dict[str, Any]:
    normalized_state = dict(state)
    for section in ("routes", "sensors", "equipment", "resources", "occupancy"):
        section_payload = normalized_state.get(section)
        if not isinstance(section_payload, dict):
            continue
        normalized_state[section] = {
            entity_id: normalize_dynamic_state_item(
                entity_state,
                section,
                entity_id=entity_id,
            )
            for entity_id, entity_state in section_payload.items()
            if isinstance(entity_state, dict)
        }
    return normalized_state


def load_dynamic_state_with_backend(
    *,
    backend: str = DEFAULT_DYNAMIC_STATE_BACKEND,
    state_dir: str | Path = DEFAULT_DYNAMIC_STATE_DIR,
    db_path: str | Path | None = None,
    dynamic_state: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    if dynamic_state is not None:
        state = normalize_in_memory_dynamic_state(dynamic_state)
        state.setdefault("_source_backend", "in_memory")
        return state

    normalized_backend = backend.lower().strip()

    if normalized_backend in {"none", "disabled"}:
        return {
            "_source_backend": "none",
            "routes": {},
            "sensors": {},
            "equipment": {},
            "resources": {},
            "occupancy": {},
        }

    if normalized_backend in {"in_memory"}:
        return {
            "_source_backend": "in_memory",
            "routes": {},
            "sensors": {},
            "equipment": {},
            "resources": {},
            "occupancy": {},
        }

    if normalized_backend in {"mock", "json", "file", "default_mock"}:
        state = load_dynamic_state(state_dir)
        state.setdefault("_source_backend", "mock")
        return state

    if normalized_backend in {"sqlite", "db"}:
        return load_dynamic_state_from_db(db_path, now=now)

    raise ValueError(f"Unsupported dynamic state backend: {backend}")


def is_state_item_stale(
    item: dict[str, Any],
    *,
    now: datetime | None = None,
) -> bool:
    now = now or datetime.now(timezone.utc)

    updated_at = parse_timestamp(item.get("updated_at"))
    ttl_seconds = item.get("ttl_seconds")

    if updated_at is None:
        return True

    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)

    if not isinstance(ttl_seconds, int | float):
        return True

    age_seconds = (now - updated_at).total_seconds()

    return age_seconds > ttl_seconds


def annotate_freshness(
    item: dict[str, Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    annotated = dict(item)
    annotated["is_stale"] = is_state_item_stale(annotated, now=now)
    return annotated


def collect_stale_warnings_from_results(
    tool_outputs: dict[str, Any],
) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []

    for tool_name, tool_output in tool_outputs.items():
        results = tool_output.get("results", {})

        if not isinstance(results, dict):
            continue

        for item_id, item in results.items():
            if isinstance(item, dict) and item.get("is_stale"):
                warnings.append(
                    {
                        "tool": tool_name,
                        "item_id": item_id,
                        "updated_at": item.get("updated_at"),
                        "ttl_seconds": item.get("ttl_seconds"),
                        "source": item.get("source"),
                    }
                )

    return warnings


def get_building_location_key(structured_incident: dict[str, Any]) -> str:
    building = structured_incident.get("building", {})
    area = building.get("area", {})

    floor = building.get("floor") or "unknown_floor"
    area_type = area.get("type") or "unknown_area"

    return f"{floor}_{area_type}"


def get_occupancy_zone_key(structured_incident: dict[str, Any]) -> str:
    building = structured_incident.get("building", {})
    route_status = structured_incident.get("route_status", {})

    floor = building.get("floor") or "unknown_floor"
    blocked_routes = route_status.get("blocked_routes", [])

    if isinstance(blocked_routes, list):
        for route in blocked_routes:
            if not isinstance(route, dict):
                continue

            direction = route.get("direction")
            if direction:
                return f"occupant_zone_{floor}_{direction}"

    area = building.get("area", {})
    area_type = area.get("type") if isinstance(area, dict) else None

    return f"occupant_zone_{floor}_{area_type or 'general'}"


def get_route_status(
    structured_incident: dict[str, Any],
    dynamic_state: dict[str, Any] | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    dynamic_state = dynamic_state or {}
    route_status = structured_incident.get("route_status", {})
    blocked_routes = route_status.get("blocked_routes", [])

    results: dict[str, Any] = {}

    state_routes = dynamic_state.get("routes", {})
    if isinstance(state_routes, dict):
        for route_id, route_state in state_routes.items():
            if isinstance(route_state, dict):
                results[route_id] = annotate_freshness(
                    normalize_dynamic_state_item(
                        route_state,
                        "routes",
                        entity_id=route_id,
                    ),
                    now=now,
                )

    # Parser observations override mock state for explicitly mentioned blocked routes.
    for route in blocked_routes:
        route_id = route.get("route_id") or "unknown_route"

        results[route_id] = {
            "route_id": route_id,
            "route_type": route.get("route_type", "unknown"),
            "direction": route.get("direction"),
            "status": "blocked",
            "blocked_reason": route.get("blocked_reason", "unknown"),
            "raw_mention": route.get("raw_mention"),
            "source": "incident_parser",
            "confidence": 0.9,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["route"],
            "is_stale": False,
        }

    if not results:
        results["primary_evacuation_route"] = {
            "route_id": "primary_evacuation_route",
            "route_type": "evacuation_route",
            "direction": None,
            "status": "unknown",
            "blocked_reason": None,
            "source": "mock_dynamic_state",
            "confidence": 0.4,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["route"],
            "is_stale": False,
        }

    return {
        "tool": "get_route_status",
        "status": "ok",
        "results": results,
    }


def get_sensor_status(
    structured_incident: dict[str, Any],
    dynamic_state: dict[str, Any] | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    dynamic_state = dynamic_state or {}
    incident = structured_incident.get("incident", {})

    fire_detected = bool(incident.get("fire_detected"))
    fire_type = incident.get("fire_type", "unknown")
    smoke_level = incident.get("smoke_level", "unknown")

    location_key = get_building_location_key(structured_incident)

    results: dict[str, Any] = {}

    state_sensors = dynamic_state.get("sensors", {})
    if isinstance(state_sensors, dict):
        for sensor_id, sensor_state in state_sensors.items():
            if isinstance(sensor_state, dict):
                results[sensor_id] = annotate_freshness(
                    normalize_dynamic_state_item(
                        sensor_state,
                        "sensors",
                        entity_id=sensor_id,
                    ),
                    now=now,
                )

    if location_key not in results:
        if smoke_level == "high":
            temperature_c = 68
            smoke_density = "high"
        elif smoke_level == "medium":
            temperature_c = 48
            smoke_density = "medium"
        elif fire_detected:
            temperature_c = 55
            smoke_density = "possible"
        else:
            temperature_c = 28
            smoke_density = "normal"

        results[location_key] = {
            "fire_detected": fire_detected,
            "fire_type": fire_type,
            "smoke_level": smoke_level,
            "smoke_density": smoke_density,
            "temperature_c": temperature_c,
            "fire_alarm_triggered": fire_detected,
            "sensor_status": "mocked",
            "source": "incident_parser_plus_mock_sensor",
            "confidence": 0.75 if fire_detected else 0.5,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["sensor"],
            "is_stale": False,
        }

    return {
        "tool": "get_sensor_status",
        "status": "ok",
        "results": results,
    }


def get_equipment_status(
    structured_incident: dict[str, Any],
    dynamic_state: dict[str, Any] | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    dynamic_state = dynamic_state or {}

    incident = structured_incident.get("incident", {})
    fire_type = incident.get("fire_type", "unknown")
    smoke_level = incident.get("smoke_level", "unknown")

    electrical_fire_detected = fire_type == "electrical_fire"
    high_smoke_detected = smoke_level == "high"

    results: dict[str, Any] = {}

    state_equipment = dynamic_state.get("equipment", {})
    if isinstance(state_equipment, dict):
        for equipment_id, equipment_state in state_equipment.items():
            if isinstance(equipment_state, dict):
                results[equipment_id] = annotate_freshness(
                    normalize_dynamic_state_item(
                        equipment_state,
                        "equipment",
                        entity_id=equipment_id,
                    ),
                    now=now,
                )

    results["power_cutoff"] = {
        "status": "recommended_check" if electrical_fire_detected else "not_required_by_mock",
        "reason": "electrical_fire_detected" if electrical_fire_detected else "no_electrical_fire_signal",
        "source": "incident_parser",
        "confidence": 0.75 if electrical_fire_detected else 0.5,
        "updated_at": current_timestamp(),
        "ttl_seconds": DEFAULT_TTL_SECONDS["equipment"],
        "is_stale": False,
    }

    results["respiratory_protection"] = {
        "status": "required_check" if high_smoke_detected else "normal_check",
        "reason": "high_smoke_detected" if high_smoke_detected else "no_high_smoke_signal",
        "source": "incident_parser",
        "confidence": 0.8 if high_smoke_detected else 0.5,
        "updated_at": current_timestamp(),
        "ttl_seconds": DEFAULT_TTL_SECONDS["equipment"],
        "is_stale": False,
    }

    if "sprinkler_system" not in results:
        results["sprinkler_system"] = {
            "status": "unknown",
            "reason": "not_connected_to_real_bms",
            "source": "mock_dynamic_state",
            "confidence": 0.3,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["equipment"],
            "is_stale": False,
        }

    if "smoke_exhaust_system" not in results:
        results["smoke_exhaust_system"] = {
            "status": "unknown",
            "reason": "not_connected_to_real_bms",
            "source": "mock_dynamic_state",
            "confidence": 0.3,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["equipment"],
            "is_stale": False,
        }

    if "fire_extinguishers" not in results:
        results["fire_extinguishers"] = {
            "status": "available",
            "reason": "default_mock_assumption",
            "source": "mock_dynamic_state",
            "confidence": 0.6,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["equipment"],
            "is_stale": False,
        }

    return {
        "tool": "get_equipment_status",
        "status": "ok",
        "results": results,
    }


def get_resource_status(
    structured_incident: dict[str, Any],
    dynamic_state: dict[str, Any] | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    dynamic_state = dynamic_state or {}

    incident = structured_incident.get("incident", {})
    route_status = structured_incident.get("route_status", {})
    people_status = incident.get("people_status", {})

    fire_detected = bool(incident.get("fire_detected"))
    smoke_level = incident.get("smoke_level", "unknown")
    possible_trapped_people = bool(people_status.get("possible_trapped_people"))
    has_blocked_route = bool(route_status.get("has_blocked_route"))

    results: dict[str, Any] = {}

    state_resources = dynamic_state.get("resources", {})
    if isinstance(state_resources, dict):
        for resource_id, resource_state in state_resources.items():
            if isinstance(resource_state, dict):
                results[resource_id] = annotate_freshness(resource_state, now=now)

    db_backed_resources = (
        dynamic_state.get("_source_backend") == SQLITE_DYNAMIC_STATE_BACKEND
    )

    if not (db_backed_resources and "fire_response_team" in results):
        results["fire_response_team"] = {
            **results.get("fire_response_team", {}),
            "status": "notify_required" if fire_detected else "standby",
            "reason": "active_fire_detected" if fire_detected else "no_active_fire_signal",
            "source": "mock_dispatch_state",
            "confidence": 0.75,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["resource"],
            "is_stale": False,
        }

    if not (db_backed_resources and "medical_team" in results):
        results["medical_team"] = {
            **results.get("medical_team", {}),
            "status": "standby_required" if possible_trapped_people else "not_required_by_mock",
            "reason": "possible_trapped_people" if possible_trapped_people else "no_trapped_people_signal",
            "source": "mock_dispatch_state",
            "confidence": 0.75 if possible_trapped_people else 0.5,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["resource"],
            "is_stale": False,
        }

    if not (db_backed_resources and "evacuation_team" in results):
        results["evacuation_team"] = {
            **results.get("evacuation_team", {}),
            "status": "dispatch_required" if has_blocked_route else "standby",
            "reason": "blocked_evacuation_route" if has_blocked_route else "no_blocked_route_signal",
            "source": "mock_dispatch_state",
            "confidence": 0.8 if has_blocked_route else 0.5,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["resource"],
            "is_stale": False,
        }

    if not (db_backed_resources and "smoke_control_team" in results):
        results["smoke_control_team"] = {
            **results.get("smoke_control_team", {}),
            "status": "check_required" if smoke_level == "high" else "standby",
            "reason": "high_smoke_detected" if smoke_level == "high" else "no_high_smoke_signal",
            "source": "mock_dispatch_state",
            "confidence": 0.7 if smoke_level == "high" else 0.5,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["resource"],
            "is_stale": False,
        }

    return {
        "tool": "get_resource_status",
        "status": "ok",
        "results": results,
    }


def get_occupancy_status(
    structured_incident: dict[str, Any],
    dynamic_state: dict[str, Any] | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    dynamic_state = dynamic_state or {}

    incident = structured_incident.get("incident", {})
    people_status = (
        incident.get("people_status", {})
        if isinstance(incident, dict)
        else {}
    )

    possible_trapped_people = bool(people_status.get("possible_trapped_people"))
    injured_people = bool(people_status.get("injured_people"))
    mentioned_people_count = people_status.get("mentioned_people_count")
    zone_id = get_occupancy_zone_key(structured_incident)

    results: dict[str, Any] = {}

    state_occupancy = dynamic_state.get("occupancy", {})
    if isinstance(state_occupancy, dict):
        for occupancy_id, occupancy_state in state_occupancy.items():
            if isinstance(occupancy_state, dict):
                results[occupancy_id] = annotate_freshness(occupancy_state, now=now)

    if zone_id not in results:
        if possible_trapped_people or injured_people:
            if possible_trapped_people:
                status = "possible"
                reason = "possible_trapped_people"
            else:
                status = "injured_reported"
                reason = "injured_people_reported"

            results[zone_id] = {
                **results.get(zone_id, {}),
                "zone_id": zone_id,
                "status": status,
                "trapped_people_estimate": mentioned_people_count,
                "injured_people_reported": injured_people,
                "reason": reason,
                "source": "incident_parser",
                "confidence": 0.75 if possible_trapped_people else 0.65,
                "updated_at": current_timestamp(),
                "ttl_seconds": DEFAULT_TTL_SECONDS["occupancy"],
                "is_stale": False,
            }

    if not results:
        results[zone_id] = {
            "zone_id": zone_id,
            "status": "unknown",
            "trapped_people_estimate": None,
            "injured_people_reported": False,
            "reason": "no_occupancy_signal",
            "source": "mock_occupancy_state",
            "confidence": 0.3,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["occupancy"],
            "is_stale": False,
        }

    return {
        "tool": "get_occupancy_status",
        "status": "ok",
        "results": results,
    }


TOOL_REGISTRY: dict[
    str,
    Callable[
        [dict[str, Any], dict[str, Any] | None],
        dict[str, Any],
    ],
] = {
    "get_route_status": get_route_status,
    "get_sensor_status": get_sensor_status,
    "get_equipment_status": get_equipment_status,
    "get_resource_status": get_resource_status,
    "get_occupancy_status": get_occupancy_status,
}


def collect_dynamic_risk_signals(
    structured_incident: dict[str, Any],
    tool_outputs: dict[str, Any],
) -> list[str]:
    incident = structured_incident.get("incident", {})
    route_status = structured_incident.get("route_status", {})
    people_status = incident.get("people_status", {})

    signals: set[str] = set()

    if route_status.get("has_blocked_route"):
        signals.add("route_blocked_confirmed")

    route_results = (
        tool_outputs.get("get_route_status", {})
        .get("results", {})
    )

    if isinstance(route_results, dict):
        for route_state in route_results.values():
            if not isinstance(route_state, dict):
                continue

            status = route_state.get("status")
            if route_state.get("is_stale"):
                signals.add("route_status_stale")
                signals.add("stale_dynamic_state")
            if status == "unknown":
                signals.add("route_status_unknown")
            if status == "blocked":
                signals.add("route_blocked_confirmed")

    sensor_results = (
        tool_outputs.get("get_sensor_status", {})
        .get("results", {})
    )
    if isinstance(sensor_results, dict):
        for sensor_state in sensor_results.values():
            if not isinstance(sensor_state, dict):
                continue
            if sensor_state.get("is_stale"):
                signals.add("sensor_status_stale")
                signals.add("stale_dynamic_state")
            smoke_level = str(sensor_state.get("smoke_level") or "").lower()
            smoke_density = str(sensor_state.get("smoke_density") or "").lower()
            if smoke_level == "high" or smoke_density == "high":
                signals.add("high_smoke_confirmed")

    if incident.get("smoke_level") == "high":
        signals.add("high_smoke_confirmed")

    if incident.get("fire_type") == "electrical_fire":
        signals.add("electrical_equipment_risk")

    if people_status.get("possible_trapped_people"):
        signals.add("possible_rescue_required")

    equipment_results = (
        tool_outputs.get("get_equipment_status", {})
        .get("results", {})
    )

    if equipment_results:
        for equipment_state in equipment_results.values():
            if not isinstance(equipment_state, dict):
                continue
            if equipment_state.get("is_stale"):
                signals.add("equipment_status_stale")
                signals.add("stale_dynamic_state")
            if equipment_state.get("status") == "unknown":
                signals.add("equipment_status_unknown")
            if equipment_state.get("status") in {"failed", "fault", "offline"}:
                signals.add("equipment_status_unknown")

    resource_results = (
        tool_outputs.get("get_resource_status", {})
        .get("results", {})
    )

    if isinstance(resource_results, dict):
        for resource_id, resource_state in resource_results.items():
            if not isinstance(resource_state, dict):
                continue

            status = resource_state.get("status")
            signal = RESOURCE_STATUS_SIGNALS.get(resource_id, {}).get(status)

            if signal:
                signals.add(signal)

    occupancy_results = (
        tool_outputs.get("get_occupancy_status", {})
        .get("results", {})
    )

    if isinstance(occupancy_results, dict):
        for occupancy_state in occupancy_results.values():
            if not isinstance(occupancy_state, dict):
                continue

            is_stale = occupancy_state.get("is_stale") is True
            status = occupancy_state.get("status")

            if is_stale:
                signals.add("occupancy_status_stale")
                signals.add("stale_dynamic_state")

            if status == "confirmed" and is_stale:
                signals.add("stale_confirmed_occupancy_requires_verification")
                continue

            if status == "confirmed":
                signals.add("trapped_people_confirmed")

                trapped_people_estimate = occupancy_state.get("trapped_people_estimate")
                if (
                    isinstance(trapped_people_estimate, int | float)
                    and trapped_people_estimate > 0
                ):
                    signals.add("trapped_people_count_confirmed")

    return sorted(signals)


def run_tools(
    structured_incident: dict[str, Any],
    *,
    state_dir: str | Path = DEFAULT_DYNAMIC_STATE_DIR,
    dynamic_state: dict[str, Any] | None = None,
    dynamic_state_backend: str = DEFAULT_DYNAMIC_STATE_BACKEND,
    dynamic_state_db_path: str | Path | None = None,
    now: datetime | None = None,
    feature_switches: set[str] | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    switches = set(feature_switches or ())

    requested_tools = structured_incident.get("tool_queries", [])

    if not isinstance(requested_tools, list):
        requested_tools = []

    state = load_dynamic_state_with_backend(
        backend=dynamic_state_backend,
        state_dir=state_dir,
        db_path=dynamic_state_db_path,
        dynamic_state=dynamic_state,
        now=now,
    )
    observations = adapt_snapshot_to_observations(state, now=now)
    if "snapshot_only" in switches or "no_temporal_history" in switches:
        latest: dict[str, dict[str, Any]] = {}
        for observation in observations:
            entity = str(observation.get("entity_id") or "")
            current = latest.get(entity)
            if current is None or (str(observation.get("observed_at") or ""), str(observation.get("observation_id") or "")) > (str(current.get("observed_at") or ""), str(current.get("observation_id") or "")):
                latest[entity] = observation
        observations = list(latest.values())
    if "no_source_reliability" in switches:
        observations = [{**item, "source_reliability": 1.0} for item in observations]
    observation_store = InMemoryObservationStore()
    invalid_observations = []
    for observation in observations:
        try:
            observation_store.append(observation)
        except ValueError as exc:
            invalid_observations.append({"observation_id": observation.get("observation_id"), "error": str(exc)})
    materialization_now = None if "no_ttl" in switches else now
    if "no_ttl" in switches and observations:
        materialization_now = max(parse_timestamp(str(item["observed_at"])) for item in observations)
    current_state = materialize_current_state(observation_store, now=materialization_now)
    reconciliation_results = []
    observations_by_entity: dict[str, list[dict[str, Any]]] = {}
    for observation in observation_store.all():
        observations_by_entity.setdefault(str(observation["entity_id"]), []).append(observation)
    for entity_id, entity_observations in sorted(observations_by_entity.items()):
        statuses = {str(item.get("status") or "unknown") for item in entity_observations if item.get("review_status") != "rejected"}
        if len(statuses) <= 1:
            continue
        entity_type = str(entity_observations[0].get("entity_type") or "")
        if "no_state_conflict_detection" in switches:
            continue
        if "no_state_reconciliation" in switches:
            continue
        reconciled = resolve_dynamic_conflict(
            entity_observations,
            high_risk=entity_type in {"route", "equipment", "occupancy"},
            now=now,
        )
        reconciliation_results.append(reconciled)
        if reconciled.get("resolution_status") == "unresolved" and entity_id in current_state:
            current_state[entity_id] = {
                **current_state[entity_id],
                "status": "unknown",
                "unresolved_conflict": True,
                "conflicts_with": [str(item.get("state_id")) for item in entity_observations],
            }
    state = materialized_state_to_snapshot(current_state, source_snapshot=state)

    tool_outputs: dict[str, Any] = {}
    executed_tools: list[str] = []
    missing_tools: list[str] = []

    for tool_name in requested_tools:
        if not isinstance(tool_name, str):
            continue

        tool = TOOL_REGISTRY.get(tool_name)

        if tool is None:
            missing_tools.append(tool_name)
            continue

        tool_outputs[tool_name] = tool(
            structured_incident,
            state,
            now=now,
        )
        executed_tools.append(tool_name)

    dynamic_risk_signals = collect_dynamic_risk_signals(
        structured_incident,
        tool_outputs,
    )

    stale_data_warnings = collect_stale_warnings_from_results(tool_outputs)

    dynamic_kg_update = build_dynamic_kg_update(
        structured_incident,
        tool_outputs,
        dynamic_risk_signals=dynamic_risk_signals,
        stale_data_warnings=stale_data_warnings,
        snapshot_id=state.get("snapshot_id"),
        state_source=state.get("_source_file"),
    )

    requires_human_confirmation = bool(
        structured_incident.get("human_confirmation_required")
        or stale_data_warnings
        or "route_blocked_confirmed" in dynamic_risk_signals
        or "route_status_unknown" in dynamic_risk_signals
        or "route_status_stale" in dynamic_risk_signals
        or "possible_rescue_required" in dynamic_risk_signals
        or "trapped_people_confirmed" in dynamic_risk_signals
        or "stale_confirmed_occupancy_requires_verification" in dynamic_risk_signals
        or "electrical_equipment_risk" in dynamic_risk_signals
        or "high_smoke_confirmed" in dynamic_risk_signals
    )

    return {
        "stage": "tool_runner_v3",
        "tool_mode": (
            "sqlite_dynamic_tools_with_state_store_and_dynamic_kg"
            if state.get("_source_backend") == SQLITE_DYNAMIC_STATE_BACKEND
            else "mock_dynamic_tools_with_state_store_and_dynamic_kg"
        ),
        "dynamic_state_backend": state.get("_source_backend"),
        "state_source": state.get("_source_file"),
        "snapshot_id": state.get("snapshot_id"),
        "snapshot_timestamp": state.get("timestamp", "unknown"),
        "requested_tools": requested_tools,
        "executed_tools": executed_tools,
        "missing_tools": missing_tools,
        "tool_results": tool_outputs,
        "dynamic_risk_signals": dynamic_risk_signals,
        "stale_data_warnings": stale_data_warnings,
        "dynamic_kg_update": dynamic_kg_update,
        "temporal_observations": observations,
        "materialized_current_state": current_state,
        "state_reconciliation": reconciliation_results,
        "temporal_resource_health": {
            **temporal_resource_health(observations, current_state),
            "invalid_observation_count": len(invalid_observations),
        },
        "invalid_observations": invalid_observations,
        "feature_switches": sorted(switches),
        "feature_execution_trace": {
            "snapshot_history": {"call_count": 0 if "snapshot_only" in switches else 1},
            "temporal_history": {"call_count": 0 if "no_temporal_history" in switches else 1},
            "ttl": {"call_count": 0 if "no_ttl" in switches else 1},
            "source_reliability": {"call_count": 0 if "no_source_reliability" in switches else 1},
            "state_conflict_detection": {"call_count": 0 if "no_state_conflict_detection" in switches else 1},
            "state_reconciliation": {"call_count": 0 if "no_state_reconciliation" in switches else 1},
            "state_refresh": {"call_count": 0},
        },
        "requires_human_confirmation": requires_human_confirmation,
    }


class ToolRunner:
    def __init__(
        self,
        *,
        state_dir: str | Path = DEFAULT_DYNAMIC_STATE_DIR,
        dynamic_state_backend: str = DEFAULT_DYNAMIC_STATE_BACKEND,
        dynamic_state_db_path: str | Path | None = None,
    ) -> None:
        self.state_dir = Path(state_dir)
        self.dynamic_state_backend = dynamic_state_backend
        self.dynamic_state_db_path = dynamic_state_db_path

    def run(self, structured_incident: dict[str, Any]) -> dict[str, Any]:
        return run_tools(
            structured_incident,
            state_dir=self.state_dir,
            dynamic_state_backend=self.dynamic_state_backend,
            dynamic_state_db_path=self.dynamic_state_db_path,
        )
