from __future__ import annotations

import hashlib
from typing import Any


INCIDENT_NODE_ID = "incident:current"


def stable_id(prefix: str, value: object) -> str:
    text = str(value).strip() or "unknown"
    safe = (
        text.lower()
        .replace(" ", "_")
        .replace("/", "_")
        .replace("\\", "_")
        .replace(":", "_")
    )

    if len(safe) <= 80:
        return f"{prefix}:{safe}"

    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}:{digest}"


def edge_id(source: str, relation: str, target: str) -> str:
    raw = f"{source}|{relation}|{target}"
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"edge:{digest}"


def add_node(
    nodes: dict[str, dict[str, Any]],
    node_id: str,
    *,
    node_type: str,
    label: str,
    properties: dict[str, Any] | None = None,
) -> None:
    existing = nodes.get(node_id, {})

    merged_properties = dict(existing.get("properties", {}))
    if properties:
        merged_properties.update(properties)

    nodes[node_id] = {
        "id": node_id,
        "type": node_type,
        "label": label,
        "properties": merged_properties,
    }


def add_edge(
    edges: dict[str, dict[str, Any]],
    source: str,
    relation: str,
    target: str,
    *,
    properties: dict[str, Any] | None = None,
) -> None:
    eid = edge_id(source, relation, target)

    edges[eid] = {
        "id": eid,
        "source": source,
        "relation": relation,
        "target": target,
        "properties": properties or {},
    }


def get_tool_results(
    tool_outputs: dict[str, Any],
    tool_name: str,
) -> dict[str, Any]:
    output = tool_outputs.get(tool_name, {})
    results = output.get("results", {})

    if isinstance(results, dict):
        return results

    return {}


def add_incident_context(
    *,
    nodes: dict[str, dict[str, Any]],
    edges: dict[str, dict[str, Any]],
    structured_incident: dict[str, Any],
) -> None:
    building = structured_incident.get("building", {})
    incident = structured_incident.get("incident", {})

    add_node(
        nodes,
        INCIDENT_NODE_ID,
        node_type="Incident",
        label="Current Incident",
        properties={
            "scenario_type": structured_incident.get("scenario_type"),
            "risk_level": structured_incident.get("risk_level"),
            "human_confirmation_required": structured_incident.get(
                "human_confirmation_required",
            ),
            "fire_detected": incident.get("fire_detected"),
            "fire_type": incident.get("fire_type"),
            "smoke_level": incident.get("smoke_level"),
        },
    )

    building_name = building.get("name")
    if building_name:
        building_node_id = stable_id("building", building_name)

        add_node(
            nodes,
            building_node_id,
            node_type="Building",
            label=building_name,
            properties={
                "building_type": building.get("type"),
            },
        )

        add_edge(
            edges,
            INCIDENT_NODE_ID,
            "located_in",
            building_node_id,
        )

    floor = building.get("floor")
    if floor:
        floor_node_id = stable_id("floor", floor)

        add_node(
            nodes,
            floor_node_id,
            node_type="Floor",
            label=floor,
        )

        add_edge(
            edges,
            INCIDENT_NODE_ID,
            "located_on_floor",
            floor_node_id,
        )

    area = building.get("area", {})
    area_type = area.get("type")
    if area_type:
        area_node_id = stable_id("area", area_type)

        add_node(
            nodes,
            area_node_id,
            node_type="Area",
            label=area_type,
            properties={
                "mentions": area.get("mentions", []),
            },
        )

        add_edge(
            edges,
            INCIDENT_NODE_ID,
            "located_in_area",
            area_node_id,
        )


def add_route_state(
    *,
    nodes: dict[str, dict[str, Any]],
    edges: dict[str, dict[str, Any]],
    tool_outputs: dict[str, Any],
) -> None:
    route_results = get_tool_results(tool_outputs, "get_route_status")

    for route_id, route_state in route_results.items():
        if not isinstance(route_state, dict):
            continue

        route_node_id = stable_id("route", route_id)
        status = route_state.get("status", "unknown")
        status_node_id = stable_id("route_status", status)

        add_node(
            nodes,
            route_node_id,
            node_type="Route",
            label=str(route_id),
            properties={
                "route_type": route_state.get("route_type"),
                "direction": route_state.get("direction"),
                "status": status,
                "blocked_reason": route_state.get("blocked_reason"),
                "confidence": route_state.get("confidence"),
                "source": route_state.get("source"),
                "updated_at": route_state.get("updated_at"),
                "ttl_seconds": route_state.get("ttl_seconds"),
                "is_stale": route_state.get("is_stale"),
            },
        )

        add_node(
            nodes,
            status_node_id,
            node_type="RouteStatus",
            label=str(status),
        )

        add_edge(
            edges,
            INCIDENT_NODE_ID,
            "has_route_state",
            route_node_id,
        )

        add_edge(
            edges,
            route_node_id,
            "has_status",
            status_node_id,
            properties={
                "confidence": route_state.get("confidence"),
                "is_stale": route_state.get("is_stale"),
            },
        )

        blocked_reason = route_state.get("blocked_reason")
        if blocked_reason:
            reason_node_id = stable_id("blocked_reason", blocked_reason)

            add_node(
                nodes,
                reason_node_id,
                node_type="BlockedReason",
                label=str(blocked_reason),
            )

            add_edge(
                edges,
                route_node_id,
                "blocked_by",
                reason_node_id,
            )


def add_sensor_state(
    *,
    nodes: dict[str, dict[str, Any]],
    edges: dict[str, dict[str, Any]],
    tool_outputs: dict[str, Any],
) -> None:
    sensor_results = get_tool_results(tool_outputs, "get_sensor_status")

    for location_id, sensor_state in sensor_results.items():
        if not isinstance(sensor_state, dict):
            continue

        location_node_id = stable_id("location", location_id)

        add_node(
            nodes,
            location_node_id,
            node_type="SensorLocation",
            label=str(location_id),
            properties={
                "fire_detected": sensor_state.get("fire_detected"),
                "fire_type": sensor_state.get("fire_type"),
                "smoke_level": sensor_state.get("smoke_level"),
                "smoke_density": sensor_state.get("smoke_density"),
                "temperature_c": sensor_state.get("temperature_c"),
                "fire_alarm_triggered": sensor_state.get("fire_alarm_triggered"),
                "sensor_status": sensor_state.get("sensor_status"),
                "confidence": sensor_state.get("confidence"),
                "source": sensor_state.get("source"),
                "updated_at": sensor_state.get("updated_at"),
                "ttl_seconds": sensor_state.get("ttl_seconds"),
                "is_stale": sensor_state.get("is_stale"),
            },
        )

        add_edge(
            edges,
            INCIDENT_NODE_ID,
            "has_sensor_state",
            location_node_id,
        )

        smoke_level = sensor_state.get("smoke_level")
        if smoke_level:
            smoke_node_id = stable_id("smoke_level", smoke_level)

            add_node(
                nodes,
                smoke_node_id,
                node_type="SmokeLevel",
                label=str(smoke_level),
            )

            add_edge(
                edges,
                location_node_id,
                "has_smoke_level",
                smoke_node_id,
                properties={
                    "is_stale": sensor_state.get("is_stale"),
                },
            )

        fire_type = sensor_state.get("fire_type")
        if fire_type and fire_type != "unknown":
            fire_type_node_id = stable_id("fire_type", fire_type)

            add_node(
                nodes,
                fire_type_node_id,
                node_type="FireType",
                label=str(fire_type),
            )

            add_edge(
                edges,
                location_node_id,
                "detects_fire_type",
                fire_type_node_id,
                properties={
                    "is_stale": sensor_state.get("is_stale"),
                },
            )


def add_equipment_state(
    *,
    nodes: dict[str, dict[str, Any]],
    edges: dict[str, dict[str, Any]],
    tool_outputs: dict[str, Any],
) -> None:
    equipment_results = get_tool_results(tool_outputs, "get_equipment_status")

    for equipment_id, equipment_state in equipment_results.items():
        if not isinstance(equipment_state, dict):
            continue

        equipment_node_id = stable_id("equipment", equipment_id)
        status = equipment_state.get("status", "unknown")
        status_node_id = stable_id("equipment_status", status)

        add_node(
            nodes,
            equipment_node_id,
            node_type="Equipment",
            label=str(equipment_id),
            properties={
                "status": status,
                "reason": equipment_state.get("reason"),
                "confidence": equipment_state.get("confidence"),
                "source": equipment_state.get("source"),
                "updated_at": equipment_state.get("updated_at"),
                "ttl_seconds": equipment_state.get("ttl_seconds"),
                "is_stale": equipment_state.get("is_stale"),
            },
        )

        add_node(
            nodes,
            status_node_id,
            node_type="EquipmentStatus",
            label=str(status),
        )

        add_edge(
            edges,
            INCIDENT_NODE_ID,
            "has_equipment_state",
            equipment_node_id,
        )

        add_edge(
            edges,
            equipment_node_id,
            "has_status",
            status_node_id,
            properties={
                "is_stale": equipment_state.get("is_stale"),
            },
        )


def add_resource_state(
    *,
    nodes: dict[str, dict[str, Any]],
    edges: dict[str, dict[str, Any]],
    tool_outputs: dict[str, Any],
) -> None:
    resource_results = get_tool_results(tool_outputs, "get_resource_status")

    for resource_id, resource_state in resource_results.items():
        if not isinstance(resource_state, dict):
            continue

        resource_node_id = stable_id("resource", resource_id)
        status = resource_state.get("status", "unknown")
        status_node_id = stable_id("resource_status", status)

        add_node(
            nodes,
            resource_node_id,
            node_type="Resource",
            label=str(resource_id),
            properties={
                "status": status,
                "reason": resource_state.get("reason"),
                "confidence": resource_state.get("confidence"),
                "source": resource_state.get("source"),
                "updated_at": resource_state.get("updated_at"),
                "ttl_seconds": resource_state.get("ttl_seconds"),
                "is_stale": resource_state.get("is_stale"),
            },
        )

        add_node(
            nodes,
            status_node_id,
            node_type="ResourceStatus",
            label=str(status),
        )

        add_edge(
            edges,
            INCIDENT_NODE_ID,
            "has_resource_state",
            resource_node_id,
        )

        add_edge(
            edges,
            resource_node_id,
            "has_status",
            status_node_id,
            properties={
                "is_stale": resource_state.get("is_stale"),
            },
        )


def add_occupancy_state(
    *,
    nodes: dict[str, dict[str, Any]],
    edges: dict[str, dict[str, Any]],
    tool_outputs: dict[str, Any],
) -> None:
    occupancy_results = get_tool_results(tool_outputs, "get_occupancy_status")

    for zone_id, occupancy_state in occupancy_results.items():
        if not isinstance(occupancy_state, dict):
            continue

        occupancy_node_id = stable_id("occupancy", zone_id)
        status = occupancy_state.get("status", "unknown")
        status_node_id = stable_id("occupancy_status", status)

        add_node(
            nodes,
            occupancy_node_id,
            node_type="OccupancyZone",
            label=str(zone_id),
            properties={
                "status": status,
                "trapped_people_estimate": occupancy_state.get(
                    "trapped_people_estimate",
                ),
                "injured_people_reported": occupancy_state.get(
                    "injured_people_reported",
                ),
                "reason": occupancy_state.get("reason"),
                "confidence": occupancy_state.get("confidence"),
                "source": occupancy_state.get("source"),
                "updated_at": occupancy_state.get("updated_at"),
                "ttl_seconds": occupancy_state.get("ttl_seconds"),
                "is_stale": occupancy_state.get("is_stale"),
            },
        )

        add_node(
            nodes,
            status_node_id,
            node_type="OccupancyStatus",
            label=str(status),
        )

        add_edge(
            edges,
            INCIDENT_NODE_ID,
            "has_occupancy_state",
            occupancy_node_id,
        )

        add_edge(
            edges,
            occupancy_node_id,
            "has_status",
            status_node_id,
            properties={
                "is_stale": occupancy_state.get("is_stale"),
            },
        )


def add_dynamic_risk_signals(
    *,
    nodes: dict[str, dict[str, Any]],
    edges: dict[str, dict[str, Any]],
    dynamic_risk_signals: list[str],
) -> None:
    for signal in dynamic_risk_signals:
        signal_node_id = stable_id("risk_signal", signal)

        add_node(
            nodes,
            signal_node_id,
            node_type="DynamicRiskSignal",
            label=signal,
        )

        add_edge(
            edges,
            INCIDENT_NODE_ID,
            "has_dynamic_risk_signal",
            signal_node_id,
        )


def add_stale_warnings(
    *,
    nodes: dict[str, dict[str, Any]],
    edges: dict[str, dict[str, Any]],
    stale_data_warnings: list[dict[str, Any]],
) -> None:
    for warning in stale_data_warnings:
        item_id = warning.get("item_id")
        if not item_id:
            continue

        stale_node_id = stable_id("stale_warning", item_id)

        add_node(
            nodes,
            stale_node_id,
            node_type="StaleDataWarning",
            label=str(item_id),
            properties={
                "tool": warning.get("tool"),
                "updated_at": warning.get("updated_at"),
                "ttl_seconds": warning.get("ttl_seconds"),
                "source": warning.get("source"),
            },
        )

        add_edge(
            edges,
            INCIDENT_NODE_ID,
            "has_stale_warning",
            stale_node_id,
        )


def build_dynamic_kg_update(
    structured_incident: dict[str, Any],
    tool_outputs: dict[str, Any],
    *,
    dynamic_risk_signals: list[str] | None = None,
    stale_data_warnings: list[dict[str, Any]] | None = None,
    snapshot_id: str | None = None,
    state_source: str | None = None,
) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[str, dict[str, Any]] = {}

    dynamic_risk_signals = dynamic_risk_signals or []
    stale_data_warnings = stale_data_warnings or []

    add_incident_context(
        nodes=nodes,
        edges=edges,
        structured_incident=structured_incident,
    )

    add_route_state(
        nodes=nodes,
        edges=edges,
        tool_outputs=tool_outputs,
    )

    add_sensor_state(
        nodes=nodes,
        edges=edges,
        tool_outputs=tool_outputs,
    )

    add_equipment_state(
        nodes=nodes,
        edges=edges,
        tool_outputs=tool_outputs,
    )

    add_resource_state(
        nodes=nodes,
        edges=edges,
        tool_outputs=tool_outputs,
    )

    add_occupancy_state(
        nodes=nodes,
        edges=edges,
        tool_outputs=tool_outputs,
    )

    add_dynamic_risk_signals(
        nodes=nodes,
        edges=edges,
        dynamic_risk_signals=dynamic_risk_signals,
    )

    add_stale_warnings(
        nodes=nodes,
        edges=edges,
        stale_data_warnings=stale_data_warnings,
    )

    node_list = sorted(nodes.values(), key=lambda item: item["id"])
    edge_list = sorted(edges.values(), key=lambda item: item["id"])

    stale_node_count = sum(
        1
        for node in node_list
        if node.get("properties", {}).get("is_stale") is True
    )

    return {
        "stage": "dynamic_kg_update_v1",
        "graph_type": "temporary_incident_state",
        "incident_node_id": INCIDENT_NODE_ID,
        "snapshot_id": snapshot_id,
        "state_source": state_source,
        "nodes": node_list,
        "edges": edge_list,
        "summary": {
            "node_count": len(node_list),
            "edge_count": len(edge_list),
            "dynamic_risk_signal_count": len(dynamic_risk_signals),
            "stale_warning_count": len(stale_data_warnings),
            "stale_state_node_count": stale_node_count,
        },
    }
