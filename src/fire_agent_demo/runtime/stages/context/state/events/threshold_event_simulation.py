from __future__ import annotations

from typing import Any


TEMPERATURE_SPIKE_THRESHOLD_C = 70.0
RAPID_TEMPERATURE_RISE_C = 20.0

HIGH_SMOKE_VALUES = {
    "high",
    "very_high",
    "dense",
    "critical",
}

FAILED_EQUIPMENT_STATUSES = {
    "failed",
    "offline",
    "fault",
    "faulty",
    "unavailable",
}

UNKNOWN_EQUIPMENT_STATUSES = {
    "unknown",
    "not_connected_to_real_bms",
}

BLOCKED_ROUTE_STATUSES = {
    "blocked",
    "closed",
    "unavailable",
}


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def _normalize_status(value: Any) -> str:
    return str(value or "").strip().lower()


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None

    if isinstance(value, int | float):
        return float(value)

    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def _is_high_smoke(sensor_state: dict[str, Any]) -> bool:
    values = {
        _normalize_status(sensor_state.get("smoke_level")),
        _normalize_status(sensor_state.get("smoke_density")),
        _normalize_status(sensor_state.get("status")),
    }

    return bool(values & HIGH_SMOKE_VALUES)


def _is_temperature_spike(sensor_state: dict[str, Any]) -> bool:
    temperature_c = _as_float(sensor_state.get("temperature_c"))

    return (
        temperature_c is not None
        and temperature_c >= TEMPERATURE_SPIKE_THRESHOLD_C
    )


def _is_rapid_temperature_rise(
    sensor_state: dict[str, Any],
    previous_sensor_state: dict[str, Any],
) -> bool:
    current_temperature = _as_float(sensor_state.get("temperature_c"))
    previous_temperature = _as_float(previous_sensor_state.get("temperature_c"))

    if current_temperature is None or previous_temperature is None:
        return False

    return current_temperature - previous_temperature >= RAPID_TEMPERATURE_RISE_C


def _make_event(
    *,
    step_index: int,
    event_index: int,
    event_type: str,
    severity: str,
    source_entities: list[str],
    trigger_reason: str,
    timestamp: str | None,
    requires_human_confirmation: bool,
) -> dict[str, Any]:
    return {
        "event_id": f"EVT_{step_index:02d}_{event_index:02d}_{event_type.upper()}",
        "event_type": event_type,
        "severity": severity,
        "source_entities": source_entities,
        "trigger_reason": trigger_reason,
        "timestamp": timestamp,
        "requires_agent_rerun": True,
        "requires_human_confirmation": requires_human_confirmation,
    }


def detect_event_candidates(
    snapshot: dict[str, Any],
    previous_snapshot: dict[str, Any] | None = None,
    *,
    step_index: int = 0,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    timestamp = snapshot.get("timestamp")
    previous_snapshot = previous_snapshot or {}

    sensors = _as_dict(snapshot.get("sensors"))
    previous_sensors = _as_dict(previous_snapshot.get("sensors"))
    equipment = _as_dict(snapshot.get("equipment"))
    routes = _as_dict(snapshot.get("routes"))
    occupancy = _as_dict(snapshot.get("occupancy"))

    event_index = 1

    for sensor_id, sensor_state in sensors.items():
        if not isinstance(sensor_state, dict):
            continue

        temperature_c = _as_float(sensor_state.get("temperature_c"))

        if _is_temperature_spike(sensor_state):
            events.append(
                _make_event(
                    step_index=step_index,
                    event_index=event_index,
                    event_type="temperature_spike_event",
                    severity="high",
                    source_entities=[str(sensor_id)],
                    trigger_reason=(
                        f"temperature_c={temperature_c} exceeds "
                        f"threshold={TEMPERATURE_SPIKE_THRESHOLD_C}"
                    ),
                    timestamp=timestamp,
                    requires_human_confirmation=True,
                )
            )
            event_index += 1

        previous_sensor_state = _as_dict(previous_sensors.get(sensor_id))
        if _is_rapid_temperature_rise(sensor_state, previous_sensor_state):
            previous_temperature = _as_float(
                previous_sensor_state.get("temperature_c")
            )
            events.append(
                _make_event(
                    step_index=step_index,
                    event_index=event_index,
                    event_type="rapid_temperature_rise_event",
                    severity="high",
                    source_entities=[str(sensor_id)],
                    trigger_reason=(
                        f"temperature rose from {previous_temperature} to "
                        f"{temperature_c}, exceeding rise threshold "
                        f"{RAPID_TEMPERATURE_RISE_C}"
                    ),
                    timestamp=timestamp,
                    requires_human_confirmation=True,
                )
            )
            event_index += 1

        if _is_high_smoke(sensor_state):
            events.append(
                _make_event(
                    step_index=step_index,
                    event_index=event_index,
                    event_type="high_smoke_event",
                    severity="high",
                    source_entities=[str(sensor_id)],
                    trigger_reason="sensor reports high smoke level or density",
                    timestamp=timestamp,
                    requires_human_confirmation=True,
                )
            )
            event_index += 1

    for equipment_id, equipment_state in equipment.items():
        if not isinstance(equipment_state, dict):
            continue

        status = _normalize_status(equipment_state.get("status"))

        if status in FAILED_EQUIPMENT_STATUSES:
            events.append(
                _make_event(
                    step_index=step_index,
                    event_index=event_index,
                    event_type="equipment_failure_event",
                    severity="high",
                    source_entities=[str(equipment_id)],
                    trigger_reason=f"equipment status is {status}",
                    timestamp=timestamp,
                    requires_human_confirmation=True,
                )
            )
            event_index += 1

        elif status in UNKNOWN_EQUIPMENT_STATUSES:
            events.append(
                _make_event(
                    step_index=step_index,
                    event_index=event_index,
                    event_type="equipment_unknown_event",
                    severity="medium",
                    source_entities=[str(equipment_id)],
                    trigger_reason=f"equipment status is {status}",
                    timestamp=timestamp,
                    requires_human_confirmation=True,
                )
            )
            event_index += 1

    for route_id, route_state in routes.items():
        if not isinstance(route_state, dict):
            continue

        status = _normalize_status(route_state.get("status"))

        if status in BLOCKED_ROUTE_STATUSES:
            events.append(
                _make_event(
                    step_index=step_index,
                    event_index=event_index,
                    event_type="route_blocked_event",
                    severity="high",
                    source_entities=[str(route_id)],
                    trigger_reason=f"route status is {status}",
                    timestamp=timestamp,
                    requires_human_confirmation=True,
                )
            )
            event_index += 1

    for zone_id, occupancy_state in occupancy.items():
        if not isinstance(occupancy_state, dict):
            continue

        status = _normalize_status(occupancy_state.get("status"))

        if status == "confirmed":
            events.append(
                _make_event(
                    step_index=step_index,
                    event_index=event_index,
                    event_type="confirmed_life_safety_event",
                    severity="critical",
                    source_entities=[str(zone_id)],
                    trigger_reason="occupancy state confirms trapped occupants",
                    timestamp=timestamp,
                    requires_human_confirmation=True,
                )
            )
            event_index += 1

        elif status == "possible":
            events.append(
                _make_event(
                    step_index=step_index,
                    event_index=event_index,
                    event_type="possible_life_safety_event",
                    severity="high",
                    source_entities=[str(zone_id)],
                    trigger_reason=(
                        "occupancy state reports possible trapped occupants "
                        "but not confirmed"
                    ),
                    timestamp=timestamp,
                    requires_human_confirmation=True,
                )
            )
            event_index += 1

    high_temperature_entities = [
        str(sensor_id)
        for sensor_id, sensor_state in sensors.items()
        if isinstance(sensor_state, dict)
        and (
            _is_temperature_spike(sensor_state)
            or _is_rapid_temperature_rise(
                sensor_state,
                _as_dict(previous_sensors.get(sensor_id)),
            )
        )
    ]

    high_smoke_entities = [
        str(sensor_id)
        for sensor_id, sensor_state in sensors.items()
        if isinstance(sensor_state, dict) and _is_high_smoke(sensor_state)
    ]

    failed_or_unknown_equipment = [
        str(equipment_id)
        for equipment_id, equipment_state in equipment.items()
        if isinstance(equipment_state, dict)
        and _normalize_status(equipment_state.get("status"))
        in FAILED_EQUIPMENT_STATUSES | UNKNOWN_EQUIPMENT_STATUSES
    ]

    if high_temperature_entities and high_smoke_entities:
        severity = "critical" if failed_or_unknown_equipment else "high"
        events.append(
            _make_event(
                step_index=step_index,
                event_index=event_index,
                event_type="suspected_fire_incident_event",
                severity=severity,
                source_entities=sorted(
                    set(
                        high_temperature_entities
                        + high_smoke_entities
                        + failed_or_unknown_equipment
                    )
                ),
                trigger_reason=(
                    "multi-source anomaly: temperature hazard and high smoke "
                    "detected"
                    + (
                        " with failed/unknown equipment"
                        if failed_or_unknown_equipment
                        else ""
                    )
                ),
                timestamp=timestamp,
                requires_human_confirmation=True,
            )
        )

    return events


def run_threshold_event_simulation(
    snapshots: list[dict[str, Any]],
) -> dict[str, Any]:
    timeline: list[dict[str, Any]] = []
    all_events: list[dict[str, Any]] = []

    previous_snapshot: dict[str, Any] | None = None

    for step_index, snapshot in enumerate(snapshots, start=1):
        events = detect_event_candidates(
            snapshot=snapshot,
            previous_snapshot=previous_snapshot,
            step_index=step_index,
        )

        all_events.extend(events)
        timeline.append(
            {
                "step_index": step_index,
                "timestamp": snapshot.get("timestamp"),
                "event_count": len(events),
                "events": events,
            }
        )

        previous_snapshot = snapshot

    latest_snapshot = snapshots[-1] if snapshots else {}
    latest_events = timeline[-1]["events"] if timeline else []

    severity_order = {
        "low": 1,
        "medium": 2,
        "high": 3,
        "critical": 4,
    }

    highest_severity = "low"
    for event in all_events:
        severity = str(event.get("severity") or "low")
        if severity_order.get(severity, 0) > severity_order.get(highest_severity, 0):
            highest_severity = severity

    return {
        "stage": "threshold_event_simulation_v1",
        "mode": "deterministic_threshold_triggered_event_candidates",
        "event_summary": {
            "snapshot_count": len(snapshots),
            "event_count": len(all_events),
            "latest_event_count": len(latest_events),
            "highest_severity": highest_severity,
            "requires_agent_rerun": any(
                bool(event.get("requires_agent_rerun")) for event in all_events
            ),
            "requires_human_confirmation": any(
                bool(event.get("requires_human_confirmation"))
                for event in all_events
            ),
        },
        "timeline": timeline,
        "events": all_events,
        "latest_event_candidates": latest_events,
        "latest_snapshot": latest_snapshot,
    }


def _collect_stale_warnings(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []

    section_to_tool = {
        "routes": "get_route_status",
        "sensors": "get_sensor_status",
        "equipment": "get_equipment_status",
        "resources": "get_resource_status",
        "occupancy": "get_occupancy_status",
    }

    for section_name, tool_name in section_to_tool.items():
        for item_id, item in _as_dict(snapshot.get(section_name)).items():
            if isinstance(item, dict) and item.get("is_stale") is True:
                warnings.append(
                    {
                        "tool": tool_name,
                        "item_id": str(item_id),
                        "updated_at": item.get("updated_at"),
                        "ttl_seconds": item.get("ttl_seconds"),
                        "source": item.get("source"),
                    }
                )

    return warnings


def _dynamic_risk_signals_from_events(
    events: list[dict[str, Any]],
) -> list[str]:
    event_type_to_signal = {
        "temperature_spike_event": "temperature_spike_detected",
        "rapid_temperature_rise_event": "rapid_temperature_rise_detected",
        "high_smoke_event": "high_smoke_confirmed",
        "equipment_failure_event": "equipment_failure_detected",
        "equipment_unknown_event": "equipment_status_unknown",
        "route_blocked_event": "route_blocked_confirmed",
        "possible_life_safety_event": "possible_rescue_required",
        "confirmed_life_safety_event": "confirmed_rescue_required",
        "suspected_fire_incident_event": "suspected_fire_incident",
    }

    signals = {
        event_type_to_signal[event["event_type"]]
        for event in events
        if event.get("event_type") in event_type_to_signal
    }

    return sorted(signals)


def build_tool_results_from_snapshot(
    snapshot: dict[str, Any],
    event_candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    event_candidates = event_candidates or []
    stale_warnings = _collect_stale_warnings(snapshot)

    dynamic_entity_count = sum(
        len(_as_dict(snapshot.get(section_name)))
        for section_name in [
            "routes",
            "sensors",
            "equipment",
            "resources",
            "occupancy",
        ]
    )

    dynamic_risk_signals = _dynamic_risk_signals_from_events(event_candidates)

    return {
        "stage": "tool_runner_v3",
        "tool_mode": "threshold_event_simulation_dynamic_state",
        "tool_results": {
            "get_route_status": {
                "tool": "get_route_status",
                "status": "ok",
                "results": _as_dict(snapshot.get("routes")),
            },
            "get_sensor_status": {
                "tool": "get_sensor_status",
                "status": "ok",
                "results": _as_dict(snapshot.get("sensors")),
            },
            "get_equipment_status": {
                "tool": "get_equipment_status",
                "status": "ok",
                "results": _as_dict(snapshot.get("equipment")),
            },
            "get_resource_status": {
                "tool": "get_resource_status",
                "status": "ok",
                "results": _as_dict(snapshot.get("resources")),
            },
            "get_occupancy_status": {
                "tool": "get_occupancy_status",
                "status": "ok",
                "results": _as_dict(snapshot.get("occupancy")),
            },
        },
        "event_candidates": event_candidates,
        "dynamic_risk_signals": dynamic_risk_signals,
        "stale_data_warnings": stale_warnings,
        "dynamic_kg_update": {
            "summary": {
                "node_count": dynamic_entity_count,
                "edge_count": dynamic_entity_count,
                "dynamic_risk_signal_count": len(dynamic_risk_signals),
                "stale_warning_count": len(stale_warnings),
                "stale_state_node_count": len(stale_warnings),
                "event_candidate_count": len(event_candidates),
            }
        },
        "requires_human_confirmation": any(
            bool(event.get("requires_human_confirmation"))
            for event in event_candidates
        ),
    }


def _build_structured_incident_from_snapshot(
    snapshot: dict[str, Any],
    event_candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    sensors = _as_dict(snapshot.get("sensors"))
    routes = _as_dict(snapshot.get("routes"))
    occupancy = _as_dict(snapshot.get("occupancy"))

    fire_detected = any(
        bool(sensor.get("fire_detected"))
        or _is_temperature_spike(sensor)
        or _is_high_smoke(sensor)
        for sensor in sensors.values()
        if isinstance(sensor, dict)
    )

    fire_type = None
    for sensor in sensors.values():
        if isinstance(sensor, dict) and sensor.get("fire_type"):
            fire_type = sensor.get("fire_type")
            break

    smoke_level = "high" if any(
        isinstance(sensor, dict) and _is_high_smoke(sensor)
        for sensor in sensors.values()
    ) else None

    blocked_routes = []
    for route_id, route_state in routes.items():
        if not isinstance(route_state, dict):
            continue

        if _normalize_status(route_state.get("status")) in BLOCKED_ROUTE_STATUSES:
            blocked_routes.append(
                {
                    "route_id": route_id,
                    "direction": route_state.get("direction"),
                    "route_type": route_state.get("route_type"),
                    "blocked_reason": route_state.get("blocked_reason"),
                    "raw_mention": route_state.get("raw_mention"),
                }
            )

    possible_or_confirmed_occupancy = any(
        isinstance(item, dict)
        and _normalize_status(item.get("status")) in {"possible", "confirmed"}
        for item in occupancy.values()
    )

    return {
        "scenario_type": "fire_emergency",
        "building": {
            "name": snapshot.get("building_name", "购物中心A"),
            "type": snapshot.get("building_type", "large_commercial_complex"),
            "floor": snapshot.get("floor", "3F"),
            "area": {
                "type": snapshot.get("area_type", "electrical_room"),
                "mentions": [snapshot.get("area_type", "electrical_room")],
            },
        },
        "incident": {
            "fire_detected": fire_detected,
            "fire_type": fire_type or "electrical_fire",
            "smoke_level": smoke_level,
            "people_status": {
                "possible_trapped_people": possible_or_confirmed_occupancy,
                "injured_people": False,
                "mentioned_people_count": None,
            },
        },
        "route_status": {
            "has_blocked_route": bool(blocked_routes),
            "blocked_routes": blocked_routes,
        },
        "risk_level": "high" if event_candidates else "medium",
        "human_confirmation_required": any(
            bool(event.get("requires_human_confirmation"))
            for event in event_candidates
        ),
    }


def _default_rule_matches() -> dict[str, Any]:
    return {
        "stage": "rule_matcher_v1",
        "matches": [
            {
                "id": "SAFETY_0086",
                "kind": "safety_constraint",
                "title": "中华人民共和国消防法",
                "priority": "high",
                "rule_type": "prohibition",
                "source_id": "SRC_REG_001",
                "source_chunk_id": "CHK_0D49422B1AAFBE02",
                "text": "任何单位、个人不得占用、堵塞、封闭疏散通道、安全出口、消防车通道",
            },
            {
                "id": "SAFETY_ELECTRICAL_001",
                "kind": "safety_constraint",
                "title": "Electrical Fire Safety Constraint",
                "priority": "high",
                "rule_type": "prohibition",
                "source_id": "SRC_RULE_DEMO",
                "source_chunk_id": "CHK_ELECTRICAL_DEMO",
                "text": "Electrical fire requires power isolation and suppression method confirmation before action.",
            },
        ],
    }


def _default_evidence_results() -> dict[str, Any]:
    return {
        "stage": "evidence_retriever_v3",
        "retriever_type": "threshold_event_simulation_demo_evidence",
        "matches": [
            {
                "chunk_id": "CHK_07FA4AB257983876",
                "title": "大型商业综合体消防安全管理规则",
                "source_id": "SRC_REG_003",
                "source_type": "regulation",
                "page_start": 9,
                "page_end": 9,
                "score": 48.401,
                "matched_triples": [
                    {
                        "triple_id": "TRIPLE_00223",
                        "text": "疏散通道 requires_status 畅通",
                        "subject": "疏散通道",
                        "relation": "requires_status",
                        "object": "畅通",
                        "source_chunk_id": "CHK_07FA4AB257983876",
                    }
                ],
                "graph_paths": [
                    {
                        "via_entity": "疏散通道",
                        "relation": "requires_status",
                        "source_chunk_id": "CHK_D87CD88F43FDE5C5",
                        "reason": "shared_kg_entity",
                    }
                ],
                "text": "大型商业综合体安全出口、疏散通道应保持畅通。",
            }
        ],
    }


def build_behavior_payload_from_snapshot(
    snapshot: dict[str, Any],
    event_candidates: list[dict[str, Any]] | None = None,
    *,
    raw_input: str | None = None,
) -> dict[str, Any]:
    event_candidates = event_candidates or []
    structured_incident = _build_structured_incident_from_snapshot(
        snapshot=snapshot,
        event_candidates=event_candidates,
    )

    return {
        "stage": "threshold_event_behavior_payload_v1",
        "raw_input": raw_input
        or "Threshold-triggered event simulation generated this incident payload.",
        "risk_level": structured_incident.get("risk_level"),
        "human_confirmation_required": structured_incident.get(
            "human_confirmation_required"
        ),
        "structured_incident": structured_incident,
        "routing_decision": {
            "routes": [
                "4C_dynamic_tools",
                "4A_cag_rules",
                "4B_kg_graphrag",
            ],
            "risk_level": structured_incident.get("risk_level"),
            "requires_human_confirmation": structured_incident.get(
                "human_confirmation_required"
            ),
        },
        "rule_matches": _default_rule_matches(),
        "evidence_results": _default_evidence_results(),
        "tool_results": build_tool_results_from_snapshot(
            snapshot=snapshot,
            event_candidates=event_candidates,
        ),
    }


def run_event_triggered_agent_demo(
    snapshots: list[dict[str, Any]],
    *,
    raw_input: str | None = None,
) -> dict[str, Any]:
    from fire_agent_demo.runtime.stages.decision.agent_brain.service import run_agent_brain
    from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker

    simulation_result = run_threshold_event_simulation(snapshots)
    latest_snapshot = _as_dict(simulation_result.get("latest_snapshot"))
    latest_event_candidates = _as_list(
        simulation_result.get("latest_event_candidates")
    )

    behavior_payload = build_behavior_payload_from_snapshot(
        snapshot=latest_snapshot,
        event_candidates=latest_event_candidates,
        raw_input=raw_input,
    )

    agent_brain = run_agent_brain(behavior_payload)
    safety_checker = run_safety_checker(agent_brain)

    return {
        "stage": "threshold_event_triggered_agent_demo_v1",
        "mode": "event_candidates_to_agent_brain_and_safety_checker",
        "event_simulation": simulation_result,
        "behavior_payload": behavior_payload,
        "agent_brain": agent_brain,
        "safety_checker": safety_checker,
    }