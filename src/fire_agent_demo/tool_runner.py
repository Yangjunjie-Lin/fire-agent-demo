from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable


DEFAULT_TTL_SECONDS = {
    "route": 300,
    "sensor": 120,
    "equipment": 600,
    "resource": 300,
}


def current_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_building_location_key(structured_incident: dict[str, Any]) -> str:
    building = structured_incident.get("building", {})
    area = building.get("area", {})

    floor = building.get("floor") or "unknown_floor"
    area_type = area.get("type") or "unknown_area"

    return f"{floor}_{area_type}"


def get_route_status(structured_incident: dict[str, Any]) -> dict[str, Any]:
    route_status = structured_incident.get("route_status", {})
    blocked_routes = route_status.get("blocked_routes", [])

    results: dict[str, Any] = {}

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
        }

    # Mock alternative route for demo use.
    if "east_evacuation_route" in results:
        results["west_evacuation_route"] = {
            "route_id": "west_evacuation_route",
            "route_type": "evacuation_route",
            "direction": "west",
            "status": "available",
            "blocked_reason": None,
            "source": "mock_dynamic_state",
            "confidence": 0.6,
            "updated_at": current_timestamp(),
            "ttl_seconds": DEFAULT_TTL_SECONDS["route"],
        }

    return {
        "tool": "get_route_status",
        "status": "ok",
        "results": results,
    }


def get_sensor_status(structured_incident: dict[str, Any]) -> dict[str, Any]:
    incident = structured_incident.get("incident", {})

    fire_detected = bool(incident.get("fire_detected"))
    fire_type = incident.get("fire_type", "unknown")
    smoke_level = incident.get("smoke_level", "unknown")

    location_key = get_building_location_key(structured_incident)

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

    return {
        "tool": "get_sensor_status",
        "status": "ok",
        "results": {
            location_key: {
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
            }
        },
    }


def get_equipment_status(structured_incident: dict[str, Any]) -> dict[str, Any]:
    incident = structured_incident.get("incident", {})
    fire_type = incident.get("fire_type", "unknown")
    smoke_level = incident.get("smoke_level", "unknown")

    electrical_fire_detected = fire_type == "electrical_fire"
    high_smoke_detected = smoke_level == "high"

    power_cutoff_status = "recommended_check" if electrical_fire_detected else "not_required_by_mock"
    respiratory_protection_status = "required_check" if high_smoke_detected else "normal_check"

    return {
        "tool": "get_equipment_status",
        "status": "ok",
        "results": {
            "sprinkler_system": {
                "status": "unknown",
                "reason": "not_connected_to_real_bms",
                "source": "mock_dynamic_state",
                "confidence": 0.3,
                "updated_at": current_timestamp(),
                "ttl_seconds": DEFAULT_TTL_SECONDS["equipment"],
            },
            "smoke_exhaust_system": {
                "status": "unknown",
                "reason": "not_connected_to_real_bms",
                "source": "mock_dynamic_state",
                "confidence": 0.3,
                "updated_at": current_timestamp(),
                "ttl_seconds": DEFAULT_TTL_SECONDS["equipment"],
            },
            "fire_extinguishers": {
                "status": "available",
                "reason": "default_mock_assumption",
                "source": "mock_dynamic_state",
                "confidence": 0.6,
                "updated_at": current_timestamp(),
                "ttl_seconds": DEFAULT_TTL_SECONDS["equipment"],
            },
            "power_cutoff": {
                "status": power_cutoff_status,
                "reason": "electrical_fire_detected" if electrical_fire_detected else "no_electrical_fire_signal",
                "source": "incident_parser",
                "confidence": 0.75 if electrical_fire_detected else 0.5,
                "updated_at": current_timestamp(),
                "ttl_seconds": DEFAULT_TTL_SECONDS["equipment"],
            },
            "respiratory_protection": {
                "status": respiratory_protection_status,
                "reason": "high_smoke_detected" if high_smoke_detected else "no_high_smoke_signal",
                "source": "incident_parser",
                "confidence": 0.8 if high_smoke_detected else 0.5,
                "updated_at": current_timestamp(),
                "ttl_seconds": DEFAULT_TTL_SECONDS["equipment"],
            },
        },
    }


def get_resource_status(structured_incident: dict[str, Any]) -> dict[str, Any]:
    incident = structured_incident.get("incident", {})
    route_status = structured_incident.get("route_status", {})
    people_status = incident.get("people_status", {})

    fire_detected = bool(incident.get("fire_detected"))
    smoke_level = incident.get("smoke_level", "unknown")
    possible_trapped_people = bool(people_status.get("possible_trapped_people"))
    has_blocked_route = bool(route_status.get("has_blocked_route"))

    return {
        "tool": "get_resource_status",
        "status": "ok",
        "results": {
            "fire_response_team": {
                "status": "notify_required" if fire_detected else "standby",
                "reason": "active_fire_detected" if fire_detected else "no_active_fire_signal",
                "source": "mock_dispatch_state",
                "confidence": 0.75,
                "updated_at": current_timestamp(),
                "ttl_seconds": DEFAULT_TTL_SECONDS["resource"],
            },
            "medical_team": {
                "status": "standby_required" if possible_trapped_people else "not_required_by_mock",
                "reason": "possible_trapped_people" if possible_trapped_people else "no_trapped_people_signal",
                "source": "mock_dispatch_state",
                "confidence": 0.75 if possible_trapped_people else 0.5,
                "updated_at": current_timestamp(),
                "ttl_seconds": DEFAULT_TTL_SECONDS["resource"],
            },
            "evacuation_team": {
                "status": "dispatch_required" if has_blocked_route else "standby",
                "reason": "blocked_evacuation_route" if has_blocked_route else "no_blocked_route_signal",
                "source": "mock_dispatch_state",
                "confidence": 0.8 if has_blocked_route else 0.5,
                "updated_at": current_timestamp(),
                "ttl_seconds": DEFAULT_TTL_SECONDS["resource"],
            },
            "smoke_control_team": {
                "status": "check_required" if smoke_level == "high" else "standby",
                "reason": "high_smoke_detected" if smoke_level == "high" else "no_high_smoke_signal",
                "source": "mock_dispatch_state",
                "confidence": 0.7 if smoke_level == "high" else 0.5,
                "updated_at": current_timestamp(),
                "ttl_seconds": DEFAULT_TTL_SECONDS["resource"],
            },
        },
    }


TOOL_REGISTRY: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "get_route_status": get_route_status,
    "get_sensor_status": get_sensor_status,
    "get_equipment_status": get_equipment_status,
    "get_resource_status": get_resource_status,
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
            if equipment_state.get("status") == "unknown":
                signals.add("equipment_status_unknown")

    return sorted(signals)


def run_tools(structured_incident: dict[str, Any]) -> dict[str, Any]:
    requested_tools = structured_incident.get("tool_queries", [])

    if not isinstance(requested_tools, list):
        requested_tools = []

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

        tool_outputs[tool_name] = tool(structured_incident)
        executed_tools.append(tool_name)

    dynamic_risk_signals = collect_dynamic_risk_signals(
        structured_incident,
        tool_outputs,
    )

    requires_human_confirmation = bool(
        structured_incident.get("human_confirmation_required")
        or "route_blocked_confirmed" in dynamic_risk_signals
        or "possible_rescue_required" in dynamic_risk_signals
        or "electrical_equipment_risk" in dynamic_risk_signals
        or "high_smoke_confirmed" in dynamic_risk_signals
    )

    return {
        "stage": "tool_runner_v1",
        "tool_mode": "mock_dynamic_tools",
        "requested_tools": requested_tools,
        "executed_tools": executed_tools,
        "missing_tools": missing_tools,
        "tool_results": tool_outputs,
        "dynamic_risk_signals": dynamic_risk_signals,
        "stale_data_warnings": [],
        "requires_human_confirmation": requires_human_confirmation,
    }


class ToolRunner:
    def run(self, structured_incident: dict[str, Any]) -> dict[str, Any]:
        return run_tools(structured_incident)