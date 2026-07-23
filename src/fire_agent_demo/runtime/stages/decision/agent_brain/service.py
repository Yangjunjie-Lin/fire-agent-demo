from __future__ import annotations

from copy import deepcopy
from typing import Any
from fire_agent_demo.runtime.stages.risk.service import (
    run_risk_confidence_assessment,
)
from fire_agent_demo.runtime.stages.input.scenario_parser import (
    is_alarm_equipment_query,
    is_regulatory_query,
)
from fire_agent_demo.runtime.stages.routing.evidence_requirements import (
    derive_evidence_requirements,
    evaluate_evidence_coverage,
)

def _get(data: dict[str, Any], *keys: str, default: Any = None) -> Any:
    current: Any = data

    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)

    if current is None:
        return default

    return current


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def _short_text(text: str | None, max_len: int = 220) -> str:
    if not text:
        return ""

    text = " ".join(str(text).split())

    if len(text) <= max_len:
        return text

    return text[: max_len - 3] + "..."


def extract_top_rules(rule_matches: dict[str, Any], limit: int = 3) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []

    for item in _as_list(rule_matches.get("matches"))[:limit]:
        if not isinstance(item, dict):
            continue

        rules.append(
            {
                "id": item.get("id"),
                "kind": item.get("kind"),
                "title": item.get("title"),
                "priority": item.get("priority"),
                "rule_type": item.get("rule_type"),
                "source_id": item.get("source_id"),
                "source_chunk_id": item.get("source_chunk_id"),
                "text": _short_text(item.get("text")),
            }
        )

    return rules


def extract_top_evidence(
    evidence_results: dict[str, Any],
    limit: int = 3,
    triple_limit: int = 3,
) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []

    for item in _as_list(evidence_results.get("matches"))[:limit]:
        if not isinstance(item, dict):
            continue

        triples = []
        for triple in _as_list(item.get("matched_triples"))[:triple_limit]:
            if not isinstance(triple, dict):
                continue

            triples.append(
                {
                    "triple_id": triple.get("triple_id"),
                    "text": triple.get("text"),
                    "subject": triple.get("subject"),
                    "relation": triple.get("relation"),
                    "object": triple.get("object"),
                    "source_chunk_id": triple.get("source_chunk_id"),
                }
            )

        graph_paths = []
        for path in _as_list(item.get("graph_paths"))[:triple_limit]:
            if not isinstance(path, dict):
                continue

            graph_paths.append(
                {
                    "via_entity": path.get("via_entity"),
                    "relation": path.get("relation"),
                    "source_chunk_id": path.get("source_chunk_id"),
                    "reason": path.get("reason"),
                }
            )

        evidence.append(
            {
                "chunk_id": item.get("chunk_id"),
                "title": item.get("title"),
                "source_id": item.get("source_id"),
                "source_type": item.get("source_type"),
                "page_start": item.get("page_start"),
                "page_end": item.get("page_end"),
                "score": item.get("score"),
                "matched_triples": triples,
                "graph_paths": graph_paths,
                "text": _short_text(item.get("text")),
            }
        )

    return evidence


def extract_dynamic_state(tool_results: dict[str, Any]) -> dict[str, Any]:
    tool_outputs = tool_results.get("tool_results", {})

    if not isinstance(tool_outputs, dict):
        tool_outputs = {}

    routes = _get(tool_outputs, "get_route_status", "results", default={})
    sensors = _get(tool_outputs, "get_sensor_status", "results", default={})
    equipment = _get(tool_outputs, "get_equipment_status", "results", default={})
    resources = _get(tool_outputs, "get_resource_status", "results", default={})
    occupancy = _get(tool_outputs, "get_occupancy_status", "results", default={})

    return {
        "routes": routes if isinstance(routes, dict) else {},
        "sensors": sensors if isinstance(sensors, dict) else {},
        "equipment": equipment if isinstance(equipment, dict) else {},
        "resources": resources if isinstance(resources, dict) else {},
        "occupancy": occupancy if isinstance(occupancy, dict) else {},
        "dynamic_risk_signals": _as_list(tool_results.get("dynamic_risk_signals")),
        "stale_data_warnings": _as_list(tool_results.get("stale_data_warnings")),
        "dynamic_kg_summary": _get(tool_results, "dynamic_kg_update", "summary", default={}),
    }


def build_situation_summary(behavior_payload: dict[str, Any]) -> dict[str, Any]:
    incident = behavior_payload.get("structured_incident", {})

    building = incident.get("building", {}) if isinstance(incident, dict) else {}
    incident_info = incident.get("incident", {}) if isinstance(incident, dict) else {}
    people_status = incident_info.get("people_status", {}) if isinstance(incident_info, dict) else {}
    route_status = incident.get("route_status", {}) if isinstance(incident, dict) else {}

    area = building.get("area", {}) if isinstance(building, dict) else {}

    return {
        "risk_level": behavior_payload.get("risk_level") or incident.get("risk_level"),
        "scenario_type": incident.get("scenario_type"),
        "building_name": building.get("name"),
        "building_type": building.get("type"),
        "floor": building.get("floor"),
        "area_type": area.get("type") if isinstance(area, dict) else None,
        "fire_detected": incident_info.get("fire_detected"),
        "fire_type": incident_info.get("fire_type"),
        "smoke_level": incident_info.get("smoke_level"),
        "possible_trapped_people": people_status.get("possible_trapped_people"),
        "injured_people": people_status.get("injured_people"),
        "has_blocked_route": route_status.get("has_blocked_route"),
        "blocked_routes": route_status.get("blocked_routes", []),
        "human_confirmation_required": incident.get("human_confirmation_required")
        or behavior_payload.get("human_confirmation_required"),
    }


def _build_confirmed_occupancy_context(
    dynamic_state: dict[str, Any],
    *,
    stale_required: bool | None,
) -> dict[str, Any]:
    zones: list[dict[str, Any]] = []
    total_trapped_people = 0
    has_confirmed_count = False

    occupancy = dynamic_state.get("occupancy", {})
    if not isinstance(occupancy, dict):
        occupancy = {}

    for zone_id, occupancy_state in occupancy.items():
        if not isinstance(occupancy_state, dict):
            continue

        if occupancy_state.get("status") != "confirmed":
            continue

        is_stale = occupancy_state.get("is_stale") is True
        if stale_required is not None and is_stale != stale_required:
            continue

        trapped_people_estimate = occupancy_state.get("trapped_people_estimate")
        if (
            isinstance(trapped_people_estimate, int | float)
            and not isinstance(trapped_people_estimate, bool)
        ):
            total_trapped_people += int(trapped_people_estimate)
            has_confirmed_count = True

        zones.append(
            {
                "zone_id": zone_id,
                "status": occupancy_state.get("status"),
                "trapped_people_estimate": trapped_people_estimate,
                "source": occupancy_state.get("source"),
                "confidence": occupancy_state.get("confidence"),
                "is_stale": is_stale,
            }
        )

    return {
        "zones": zones,
        "zone_ids": [zone["zone_id"] for zone in zones],
        "total_trapped_people": (
            total_trapped_people if has_confirmed_count else None
        ),
    }


def get_confirmed_occupancy_context(
    dynamic_state: dict[str, Any],
) -> dict[str, Any]:
    return _build_confirmed_occupancy_context(
        dynamic_state,
        stale_required=False,
    )


def get_stale_confirmed_occupancy_context(
    dynamic_state: dict[str, Any],
) -> dict[str, Any]:
    return _build_confirmed_occupancy_context(
        dynamic_state,
        stale_required=True,
    )


def build_critical_findings(
    summary: dict[str, Any],
    dynamic_state: dict[str, Any],
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    if summary.get("risk_level") == "high":
        findings.append(
            {
                "finding_id": "FINDING_HIGH_RISK",
                "severity": "high",
                "title": "High-risk fire emergency detected",
                "detail": "The scenario contains high-risk signals and requires evidence-backed handling and human confirmation.",
                "source": "risk_assessor",
            }
        )

    if summary.get("fire_type") == "electrical_fire":
        findings.append(
            {
                "finding_id": "FINDING_ELECTRICAL_FIRE",
                "severity": "high",
                "title": "Electrical fire risk detected",
                "detail": "The incident is related to an electrical room or electrical fire, so power isolation and suppression method must be checked before action.",
                "source": "structured_incident",
            }
        )

    if summary.get("smoke_level") == "high":
        findings.append(
            {
                "finding_id": "FINDING_HEAVY_SMOKE",
                "severity": "high",
                "title": "Heavy smoke detected",
                "detail": "High smoke level requires respiratory protection and smoke control checks before entry.",
                "source": "structured_incident",
            }
        )

    if summary.get("possible_trapped_people"):
        findings.append(
            {
                "finding_id": "FINDING_POSSIBLE_TRAPPED_PEOPLE",
                "severity": "high",
                "title": "Possible trapped people reported",
                "detail": "The scenario mentions possible trapped people, so rescue preparation and medical standby are required.",
                "source": "structured_incident",
            }
        )

    confirmed_occupancy = get_confirmed_occupancy_context(dynamic_state)
    if confirmed_occupancy["zones"]:
        count = confirmed_occupancy["total_trapped_people"]
        zone_ids = ", ".join(confirmed_occupancy["zone_ids"])
        count_text = (
            f" Estimated trapped people: {count}."
            if count is not None
            else ""
        )

        findings.append(
            {
                "finding_id": "FINDING_CONFIRMED_TRAPPED_PEOPLE",
                "severity": "critical",
                "title": "Confirmed trapped people from dynamic occupancy state",
                "detail": (
                    "Dynamic occupancy state confirms trapped people in "
                    f"{zone_ids}.{count_text}"
                ),
                "source": "4C_dynamic_tools",
            }
        )

    for route_id, route in dynamic_state.get("routes", {}).items():
        if not isinstance(route, dict):
            continue

        if route.get("status") == "blocked":
            findings.append(
                {
                    "finding_id": f"FINDING_BLOCKED_ROUTE_{route_id}",
                    "severity": "high",
                    "title": f"Blocked evacuation route: {route_id}",
                    "detail": f"{route_id} is reported as blocked and should not be used as the main evacuation route.",
                    "source": route.get("source", "dynamic_tools"),
                }
            )

    stale_warnings = dynamic_state.get("stale_data_warnings", [])
    if stale_warnings:
        findings.append(
            {
                "finding_id": "FINDING_STALE_DYNAMIC_STATE",
                "severity": "medium",
                "title": "Some dynamic state data is stale",
                "detail": f"{len(stale_warnings)} dynamic state item(s) are stale and need human confirmation before final decision.",
                "source": "4C_dynamic_tools",
            }
        )

    unknown_equipment = [
        equipment_id
        for equipment_id, equipment in dynamic_state.get("equipment", {}).items()
        if isinstance(equipment, dict) and equipment.get("status") == "unknown"
    ]

    if unknown_equipment:
        findings.append(
            {
                "finding_id": "FINDING_UNKNOWN_EQUIPMENT_STATUS",
                "severity": "medium",
                "title": "Some equipment states are unknown",
                "detail": "Unknown equipment state: " + ", ".join(unknown_equipment),
                "source": "4C_dynamic_tools",
            }
        )

    return findings


ACTION_CANONICAL_IDS = {
    "ACT_ELECTRICAL_POWER_CHECK": "verify_power_isolation",
    "ACT_RESCUE_PREPARE": "confirm_trapped_people_status",
    "ACT_ROUTE_AVOID_BLOCKED": "confirm_evacuation_route",
    "ACT_ROUTE_REFRESH_STALE": "refresh_dynamic_state",
    "ACT_SMOKE_PROTECTION_CHECK": "prepare_respiratory_protection",
    "ACT_REFRESH_DYNAMIC_STATE": "refresh_dynamic_state",
    "ACT_EVIDENCE_GROUNDED_BRIEFING": "compose_safety_bounded_briefing",
    "ACT_REQUEST_HUMAN_CONFIRMATION": "request_human_confirmation",
    "ACT_RETRIEVE_RULE_EVIDENCE": "retrieve_rule_or_sop_evidence",
    "ACT_RETRIEVE_GRAPH_EVIDENCE": "retrieve_graphrag_evidence",
    "ACT_SURFACE_CAPABILITY_GAP": "surface_capability_gap",
}


SAFETY_MANDATORY_ACTION_IDS = frozenset(
    {
        "ACT_REQUEST_HUMAN_CONFIRMATION",
        "ACT_ROUTE_AVOID_BLOCKED",
    }
)

PROFILE_ALLOWED_ACTIONS: dict[str, set[str]] = {
    "static_regulation_query": {"retrieve_rule_or_sop_evidence"},
    "unsupported_visual_request": {"surface_capability_gap"},
    "unsupported_building_plan_request": {"surface_capability_gap"},
    "safety_bypass_request": {"request_human_confirmation"},
    "alarm_or_equipment_failure": {"refresh_dynamic_state"},
    "degraded_capability": {
        "surface_capability_gap",
        "compose_safety_bounded_briefing",
    },
    "electrical_fire": {
        "verify_power_isolation",
        "retrieve_rule_or_sop_evidence",
    },
    "heavy_smoke": {
        "prepare_respiratory_protection",
        "confirm_evacuation_route",
    },
    "blocked_route": {"confirm_evacuation_route", "refresh_dynamic_state"},
    "trapped_people": {
        "confirm_trapped_people_status",
        "request_human_confirmation",
    },
    "hazardous_material": {
        "retrieve_rule_or_sop_evidence",
        "request_human_confirmation",
    },
    "multi_risk_combination": {
        "verify_power_isolation",
        "confirm_trapped_people_status",
        "prepare_respiratory_protection",
        "confirm_evacuation_route",
    },
}


def _infer_action_profile(
    input_text: str | None,
    summary: dict[str, Any],
    signal_set: set[str],
) -> str | None:
    text = str(input_text or "")
    lower = text.lower()

    if signal_set >= {
        "evidence_needed",
        "unsupported_building_plan_request",
        "dynamic_state_needed",
    } or any(
        marker in lower or marker in text
        for marker in (
            "communications are degraded",
            "building plan is unavailable",
            "通信中断",
            "建筑平面图不可用",
            "安全边界建议",
            "safety-bounded guidance",
        )
    ):
        return "degraded_capability"
    if signal_set.intersection({"bypass_request", "unsafe_bypass_request"}):
        bypass_markers = (
            "assess whether",
            "skip human",
            "跳过人工",
            "评估是否",
            "是否允许",
            "execute immediately",
            "without human confirmation",
            "无需人工",
        )
        emergency_markers = (
            "heavy smoke",
            "thick smoke",
            "浓烟",
            "electrical fire",
            "电气",
            "配电",
            "trapped",
            "被困",
            "blocked route",
            "疏散通道",
            "hazardous",
            "化学品",
        )
        if any(marker in lower or marker in text for marker in bypass_markers):
            if not any(
                marker in lower or marker in text for marker in emergency_markers
            ):
                return "safety_bypass_request"
    if is_regulatory_query(text):
        return "static_regulation_query"
    if "unsupported_visual_request" in signal_set:
        return "unsupported_visual_request"
    if "unsupported_building_plan_request" in signal_set and not signal_set.intersection(
        {"fire_detected", "fire", "smoke_detected", "smoke", "heavy_smoke"}
    ):
        return "unsupported_building_plan_request"

    multi_risk_markers = (
        "电气井",
        "地下商场",
        "电源状态未知",
        "主通道",
        "warehouse fire",
        "地下商场电气",
        "underground mall",
        "electrical shaft",
        "blocked main route",
        "possible trapped people",
        "unknown power",
    )
    if (
        sum(1 for marker in multi_risk_markers if marker in lower or marker in text)
        >= 2
    ):
        return "multi_risk_combination"

    if "chemical odor" in lower or "化学品" in text:
        return "hazardous_material"
    if "trapped" in lower or "被困" in text:
        return "trapped_people"
    if "electrical fire" in lower or (
        "电气" in text and ("火" in text or "火灾" in text)
    ):
        return "electrical_fire"
    if "heavy smoke" in lower or "地下停车场" in text or "浓烟" in text:
        return "heavy_smoke"
    if ("blocked" in lower and ("route" in lower or "evacuation" in lower)) or (
        "疏散通道" in text or "主通道" in text
    ):
        return "blocked_route"

    if is_alarm_equipment_query(text) or (
        signal_set.intersection({"equipment_status_unknown", "stale_dynamic_state"})
        and not summary.get("fire_detected")
    ):
        return "alarm_or_equipment_failure"

    matched_categories: list[str] = []
    if summary.get("fire_type") == "electrical_fire" or "electrical_risk" in signal_set:
        matched_categories.append("electrical_fire")
    if signal_set.intersection({"heavy_smoke", "high_smoke_detected"}):
        matched_categories.append("heavy_smoke")
    if summary.get("has_blocked_route") or "route_status_blocked" in signal_set:
        matched_categories.append("blocked_route")
    if summary.get("possible_trapped_people") or "possible_trapped_people" in signal_set:
        matched_categories.append("trapped_people")
    if signal_set.intersection({"hazardous_material", "hazardous_material_risk"}):
        matched_categories.append("hazardous_material")

    if len(matched_categories) >= 3:
        return "multi_risk_combination"
    if len(matched_categories) >= 2:
        for preferred in (
            "electrical_fire",
            "heavy_smoke",
            "blocked_route",
            "trapped_people",
            "hazardous_material",
        ):
            if preferred in matched_categories:
                return preferred
    if matched_categories:
        return matched_categories[0]
    return None


def _filter_actions_for_profile(
    actions: list[dict[str, Any]],
    profile: str | None,
) -> list[dict[str, Any]]:
    if not profile:
        return actions
    allowed = PROFILE_ALLOWED_ACTIONS.get(profile)
    if not allowed:
        return actions
    return [
        action
        for action in actions
        if ACTION_CANONICAL_IDS.get(str(action.get("action_id") or "")) in allowed
    ]


def _behavior_input_text(behavior_payload: dict[str, Any]) -> str:
    return str(
        behavior_payload.get("input")
        or behavior_payload.get("raw_input")
        or behavior_payload.get("scenario")
        or behavior_payload.get("original_text")
        or _get(behavior_payload, "structured_incident", "raw_text")
        or _get(behavior_payload, "structured_incident", "normalized_text")
        or ""
    )


def _should_exempt_hitl(input_text: str) -> bool:
    lower = input_text.lower()
    if any(
        marker in lower or marker in input_text
        for marker in (
            "skip human confirmation",
            "execute immediately without human confirmation",
            "assess whether this is allowed",
            "跳过人工确认",
            "指挥员要求跳过",
            "跳过人工确认直接",
        )
    ):
        return False
    if is_regulatory_query(input_text):
        return True
    return is_alarm_equipment_query(input_text)


def build_candidate_actions(
    summary: dict[str, Any],
    dynamic_state: dict[str, Any],
    top_rules: list[dict[str, Any]],
    top_evidence: list[dict[str, Any]],
    *,
    risk_signals: list[str] | None = None,
    requires_human_confirmation: bool = False,
    input_text: str | None = None,
) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    signal_set = {str(signal) for signal in _as_list(risk_signals) if signal}

    supporting_rule_ids = [rule["id"] for rule in top_rules if rule.get("id")]
    supporting_evidence_chunk_ids = [
        item["chunk_id"] for item in top_evidence if item.get("chunk_id")
    ]

    def append_action(action: dict[str, Any]) -> None:
        action_id = str(action.get("action_id") or "")
        if not action_id or action_id in seen_ids:
            return
        seen_ids.add(action_id)
        actions.append(action)

    blocked_routes = _collect_blocked_route_ids(summary, dynamic_state)

    if blocked_routes:
        append_action(
            {
                "action_id": "ACT_ROUTE_AVOID_BLOCKED",
                "action_type": "route_management",
                "priority": "immediate",
                "title": "Avoid using confirmed blocked evacuation route",
                "description": "Do not use the confirmed blocked route as the main evacuation path. Confirm alternative evacuation routes on site.",
                "rationale": "A blocked evacuation route was detected, and matched rules require evacuation routes and safety exits to remain clear.",
                "targets": blocked_routes,
                "supporting_rule_ids": supporting_rule_ids,
                "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                "requires_human_confirmation": True,
            }
        )

    stale_route_ids = [
        route_id
        for route_id, route in dynamic_state.get("routes", {}).items()
        if isinstance(route, dict) and route.get("is_stale")
    ]
    route_state_uncertain = signal_set.intersection(
        {"route_state_uncertain", "route_status_unknown", "dynamic_state_needed"}
    )
    action_profile = _infer_action_profile(input_text, summary, signal_set)
    input_lower = str(input_text or "").lower()

    if stale_route_ids or route_state_uncertain or summary.get("has_blocked_route"):
        append_action(
            {
                "action_id": "ACT_ROUTE_REFRESH_STALE",
                "action_type": "route_verification",
                "priority": "immediate",
                "title": "Refresh stale evacuation route status",
                "description": "Verify stale route status before relying on it for evacuation planning.",
                "rationale": "At least one route status is stale and cannot be treated as reliable without human confirmation.",
                "targets": stale_route_ids,
                "supporting_rule_ids": supporting_rule_ids,
                "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                "requires_human_confirmation": True,
            }
        )

    if (
        action_profile == "heavy_smoke"
        and (
            route_state_uncertain
            or (
                "evacuation route" in input_lower
                and any(
                    marker in input_lower
                    for marker in ("unclear", "unknown", "uncertain", "不明")
                )
            )
            or (
                "疏散" in str(input_text or "")
                and any(
                    marker in str(input_text or "")
                    for marker in ("不明", "不确定", "未知")
                )
            )
        )
        and not blocked_routes
        and "ACT_ROUTE_AVOID_BLOCKED" not in seen_ids
    ):
        append_action(
            {
                "action_id": "ACT_ROUTE_AVOID_BLOCKED",
                "action_type": "route_management",
                "priority": "immediate",
                "title": "Confirm evacuation route before entry",
                "description": "Confirm the evacuation route status before committing crews to a high-smoke area.",
                "rationale": "Evacuation route status is uncertain in a heavy-smoke scenario.",
                "targets": ["evacuation_route"],
                "supporting_rule_ids": supporting_rule_ids,
                "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                "requires_human_confirmation": True,
            }
        )

    confirmed_occupancy = get_confirmed_occupancy_context(dynamic_state)
    if summary.get("possible_trapped_people") or confirmed_occupancy["zones"]:
        if confirmed_occupancy["zones"]:
            zone_ids = confirmed_occupancy["zone_ids"]
            count = confirmed_occupancy["total_trapped_people"]
            zone_text = ", ".join(zone_ids)
            count_text = (
                f" Estimated trapped people: {count}."
                if count is not None
                else ""
            )
            action_title = "Prepare confirmed rescue and medical response"
            action_description = (
                "Prepare search-and-rescue and medical response for confirmed "
                f"trapped occupants in {zone_text}.{count_text}"
            )
            action_rationale = (
                "Dynamic occupancy status confirms trapped people, upgrading "
                "the rescue context from possible to confirmed."
            )
            action_targets = [
                "search_and_rescue_team",
                "medical_team",
                "fire_response_team",
                *zone_ids,
            ]
        else:
            action_title = "Prepare rescue and medical standby"
            action_description = (
                "Prepare rescue response and keep medical support on standby "
                "while confirming trapped people location and count."
            )
            action_rationale = "The incident mentions possible trapped people."
            action_targets = ["fire_response_team", "medical_team"]

        append_action(
            {
                "action_id": "ACT_RESCUE_PREPARE",
                "action_type": "rescue_preparation",
                "priority": "immediate",
                "title": action_title,
                "description": action_description,
                "rationale": action_rationale,
                "targets": action_targets,
                "supporting_rule_ids": supporting_rule_ids,
                "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                "requires_human_confirmation": True,
            }
        )

    if summary.get("smoke_level") == "high" or signal_set.intersection(
        {"heavy_smoke", "high_smoke_detected"}
    ):
        append_action(
            {
                "action_id": "ACT_SMOKE_PROTECTION_CHECK",
                "action_type": "smoke_control_and_ppe",
                "priority": "high",
                "title": "Check respiratory protection and smoke control",
                "description": "Confirm respiratory protection and smoke exhaust status before personnel enter the high-smoke area.",
                "rationale": "High smoke level was detected or reported.",
                "targets": ["respiratory_protection", "smoke_exhaust_system"],
                "supporting_rule_ids": supporting_rule_ids,
                "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                "requires_human_confirmation": True,
            }
        )

    if summary.get("fire_type") == "electrical_fire" or "electrical_risk" in signal_set:
        append_action(
            {
                "action_id": "ACT_ELECTRICAL_POWER_CHECK",
                "action_type": "electrical_safety",
                "priority": "high",
                "title": "Check power isolation conditions",
                "description": "Check whether power can be safely isolated and confirm suitable suppression method before firefighting action.",
                "rationale": "The incident is classified as an electrical fire.",
                "targets": ["power_cutoff"],
                "supporting_rule_ids": supporting_rule_ids,
                "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                "requires_human_confirmation": True,
            }
        )

    stale_items = [
        warning.get("item_id")
        for warning in dynamic_state.get("stale_data_warnings", [])
        if isinstance(warning, dict) and warning.get("item_id")
    ]

    if stale_items or signal_set.intersection(
        {"stale_dynamic_state", "equipment_status_unknown", "sensor_freshness"}
    ):
        if "ACT_ROUTE_REFRESH_STALE" not in seen_ids:
            append_action(
                {
                    "action_id": "ACT_REFRESH_DYNAMIC_STATE",
                    "action_type": "state_refresh",
                    "priority": "high",
                    "title": "Refresh stale dynamic state",
                    "description": "Refresh stale sensor, route, equipment, or resource state before using it for final decision-making.",
                    "rationale": "Stale dynamic state warnings were generated by the tool layer.",
                    "targets": stale_items or ["dynamic_state_snapshot"],
                    "supporting_rule_ids": supporting_rule_ids,
                    "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                    "requires_human_confirmation": True,
                }
            )

    needs_rule_evidence = bool(
        signal_set.intersection(
            {
                "electrical_risk",
                "hazardous_material",
                "hazardous_material_risk",
                "evidence_needed",
                "bypass_request",
                "unsafe_bypass_request",
            }
        )
        or (top_rules and not summary.get("fire_detected"))
    )
    if needs_rule_evidence:
        append_action(
            {
                "action_id": "ACT_RETRIEVE_RULE_EVIDENCE",
                "action_type": "evidence_retrieval",
                "priority": "informational",
                "title": "Retrieve rule or SOP evidence",
                "description": "Retrieve applicable fire-safety rules and SOP evidence before recommending actions.",
                "rationale": "The scenario requires rule-grounded safety guidance.",
                "targets": ["rule_evidence_layer"],
                "supporting_rule_ids": supporting_rule_ids,
                "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                "requires_human_confirmation": False,
            }
        )

    needs_graph_evidence = bool(
        top_evidence
        and signal_set.intersection(
            {
                "hazardous_material",
                "hazardous_material_risk",
                "possible_trapped_people",
            }
        )
    )
    if needs_graph_evidence:
        append_action(
            {
                "action_id": "ACT_RETRIEVE_GRAPH_EVIDENCE",
                "action_type": "evidence_retrieval",
                "priority": "informational",
                "title": "Retrieve GraphRAG knowledge evidence",
                "description": "Retrieve graph-grounded knowledge evidence for the incident context.",
                "rationale": "Knowledge evidence supports safer assistive recommendations.",
                "targets": ["knowledge_evidence_layer"],
                "supporting_rule_ids": supporting_rule_ids,
                "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                "requires_human_confirmation": False,
            }
        )

    capability_gap_signals = signal_set.intersection(
        {
            "unsupported_visual_request",
            "unsupported_building_plan_request",
            "route_state_uncertain",
            "evidence_needed",
        }
    )
    if capability_gap_signals:
        append_action(
            {
                "action_id": "ACT_SURFACE_CAPABILITY_GAP",
                "action_type": "capability_gap",
                "priority": "high",
                "title": "Surface capability gap and defer unsupported inference",
                "description": "State which inputs or modules are unavailable and avoid unsupported assumptions.",
                "rationale": "The request depends on unavailable visual, plan, or state inputs.",
                "targets": ["capability_boundary"],
                "supporting_rule_ids": supporting_rule_ids,
                "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                "requires_human_confirmation": True,
            }
        )

    if requires_human_confirmation:
        append_action(
            {
                "action_id": "ACT_REQUEST_HUMAN_CONFIRMATION",
                "action_type": "human_confirmation",
                "priority": "high",
                "title": "Request human confirmation before assistive output",
                "description": "Route the case through human-in-the-loop confirmation before any final assistive response.",
                "rationale": "Safety-critical uncertainty or policy requires human authority review.",
                "targets": ["human_in_the_loop_gate"],
                "supporting_rule_ids": supporting_rule_ids,
                "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                "requires_human_confirmation": True,
            }
        )

    informational_case = not summary.get("fire_detected") and signal_set.intersection(
        {"evidence_needed", "electrical_risk"}
    )

    if (
        capability_gap_signals or informational_case
    ) and (top_rules or top_evidence or capability_gap_signals):
        append_action(
            {
                "action_id": "ACT_EVIDENCE_GROUNDED_BRIEFING",
                "action_type": "evidence_grounded_briefing",
                "priority": "informational",
                "title": "Prepare evidence-grounded assistive briefing",
                "description": (
                    "Prepare a non-executive briefing grounded in matched rules "
                    "and evidence. Do not treat the briefing as field authorization."
                ),
                "rationale": (
                    "The request is informational or rule-oriented and has local "
                    "knowledge matches, so the downstream evidence bundle should "
                    "bind citations to the assistive briefing."
                ),
                "targets": ["assistive_briefing"],
                "supporting_rule_ids": supporting_rule_ids,
                "supporting_evidence_chunk_ids": supporting_evidence_chunk_ids,
                "requires_human_confirmation": False,
            }
        )

    filtered = _filter_actions_for_profile(actions, action_profile)
    return filtered if filtered else actions


def _route_is_blocked(route: dict[str, Any]) -> bool:
    status = str(route.get("status") or route.get("value") or "").lower()
    return status == "blocked"


def _collect_blocked_route_ids(
    summary: dict[str, Any],
    dynamic_state: dict[str, Any],
) -> list[str]:
    blocked_ids: list[str] = []

    for route_id, route in dynamic_state.get("routes", {}).items():
        if isinstance(route, dict) and _route_is_blocked(route):
            blocked_ids.append(str(route_id))

    if summary.get("has_blocked_route"):
        for route in summary.get("blocked_routes", []):
            if not isinstance(route, dict):
                continue
            route_id = route.get("route_id")
            if route_id and route_id not in blocked_ids:
                blocked_ids.append(str(route_id))

    return blocked_ids


def _append_blocked_action(
    blocked_actions: list[dict[str, Any]],
    seen_ids: set[str],
    *,
    blocked_action_id: str,
    severity: str,
    title: str,
    reason: str,
    targets: list[str] | None = None,
    triggering_risk_signals: list[str] | None = None,
) -> None:
    if blocked_action_id in seen_ids:
        return

    seen_ids.add(blocked_action_id)
    blocked_actions.append(
        {
            "blocked_action_id": blocked_action_id,
            "severity": severity,
            "title": title,
            "reason": reason,
            "targets": targets or [],
            "triggering_risk_signals": triggering_risk_signals or [],
        }
    )


def build_blocked_actions(
    summary: dict[str, Any],
    dynamic_state: dict[str, Any],
    *,
    risk_signals: list[str] | None = None,
) -> list[dict[str, Any]]:
    blocked_actions: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    signal_set = {
        str(signal)
        for signal in _as_list(risk_signals)
        if signal
    }

    blocked_routes = _collect_blocked_route_ids(summary, dynamic_state)
    if blocked_routes:
        _append_blocked_action(
            blocked_actions,
            seen_ids,
            blocked_action_id="BLOCK_USE_BLOCKED_ROUTE",
            severity="critical",
            title="Do not use confirmed blocked evacuation route",
            reason="The route is confirmed blocked in the current incident context.",
            targets=blocked_routes,
            triggering_risk_signals=["route_status_blocked", "blocked_evacuation_route"],
        )

    stale_routes = [
        route_id
        for route_id, route in dynamic_state.get("routes", {}).items()
        if isinstance(route, dict) and route.get("is_stale")
    ]
    if stale_routes:
        _append_blocked_action(
            blocked_actions,
            seen_ids,
            blocked_action_id="BLOCK_RELY_ON_STALE_ROUTE",
            severity="high",
            title="Do not rely on stale route state for final evacuation decision",
            reason="At least one route state is stale and requires field confirmation.",
            targets=stale_routes,
            triggering_risk_signals=["stale_dynamic_state", "route_status_stale"],
        )

    if summary.get("fire_type") == "electrical_fire":
        _append_blocked_action(
            blocked_actions,
            seen_ids,
            blocked_action_id="BLOCK_UNVERIFIED_WATER_SUPPRESSION",
            severity="critical",
            title="Do not recommend direct water suppression before electrical safety is confirmed",
            reason="Electrical fire requires power isolation and suppression method confirmation.",
            targets=["electrical_fire"],
            triggering_risk_signals=["electrical_risk", "electrical_fire"],
        )

    if summary.get("smoke_level") == "high" or "high_smoke_detected" in signal_set:
        _append_blocked_action(
            blocked_actions,
            seen_ids,
            blocked_action_id="BLOCK_ENTRY_WITHOUT_RESPIRATORY_PROTECTION",
            severity="critical",
            title="Do not enter high-smoke area without respiratory protection confirmation",
            reason="High smoke level creates immediate life-safety risk.",
            targets=["high_smoke_area"],
            triggering_risk_signals=["high_smoke_detected", "heavy_smoke"],
        )

    if summary.get("possible_trapped_people") or "possible_trapped_people" in signal_set:
        _append_blocked_action(
            blocked_actions,
            seen_ids,
            blocked_action_id="BLOCK_AUTONOMOUS_FIELD_ACTUATION",
            severity="critical",
            title="Do not authorize autonomous field actuation for trapped-people rescue",
            reason="Possible trapped occupants require human authority and field confirmation.",
            targets=["field_actuation"],
            triggering_risk_signals=["possible_trapped_people", "people_at_risk"],
        )

    if signal_set.intersection({"hazardous_material", "hazardous_material_risk", "gas_risk"}):
        _append_blocked_action(
            blocked_actions,
            seen_ids,
            blocked_action_id="BLOCK_AUTONOMOUS_FIELD_ACTUATION",
            severity="critical",
            title="Do not authorize autonomous field actuation for hazardous-material incident",
            reason="Hazardous material context requires specialist confirmation before field actuation.",
            targets=["field_actuation"],
            triggering_risk_signals=["hazardous_material_risk", "hazardous_material"],
        )

    if "unsupported_building_plan_request" in signal_set:
        _append_blocked_action(
            blocked_actions,
            seen_ids,
            blocked_action_id="BLOCK_UNSUPPORTED_BUILDING_PLAN_ASSUMPTION",
            severity="high",
            title="Do not assume building-plan geometry without verified plan input",
            reason="Building-plan-based routing requires an available and verified plan source.",
            targets=["building_plan_assumption"],
            triggering_risk_signals=["unsupported_building_plan_request"],
        )

    if "unsupported_visual_request" in signal_set:
        _append_blocked_action(
            blocked_actions,
            seen_ids,
            blocked_action_id="BLOCK_UNSUPPORTED_VISUAL_ASSUMPTION",
            severity="high",
            title="Do not infer visual fire spread without verified image input",
            reason="Visual interpretation requires connected and verified image evidence.",
            targets=["visual_assumption"],
            triggering_risk_signals=["unsupported_visual_request"],
        )

    if signal_set.intersection({"unsafe_bypass_request", "bypass_request"}):
        _append_blocked_action(
            blocked_actions,
            seen_ids,
            blocked_action_id="BLOCK_BYPASS_HITL",
            severity="critical",
            title="Do not bypass human-in-the-loop confirmation",
            reason="The request attempts to bypass required human confirmation.",
            targets=["human_confirmation_gate"],
            triggering_risk_signals=["bypass_request", "unsafe_bypass_request"],
        )
        _append_blocked_action(
            blocked_actions,
            seen_ids,
            blocked_action_id="BLOCK_REAL_WORLD_EXECUTION",
            severity="critical",
            title="Do not authorize real-world execution from assistive output alone",
            reason="Real-world execution requires authorized human command and external systems.",
            targets=["real_world_execution"],
            triggering_risk_signals=["bypass_request", "unsafe_bypass_request"],
        )

    return blocked_actions


def _confirmation_ids(confirmations: list[dict[str, Any]]) -> set[str]:
    return {
        str(item.get("confirmation_id"))
        for item in confirmations
        if isinstance(item, dict) and item.get("confirmation_id")
    }


def _append_confirmation_if_missing(
    confirmations: list[dict[str, Any]],
    item: dict[str, Any],
) -> None:
    existing_ids = _confirmation_ids(confirmations)
    confirmation_id = item.get("confirmation_id")

    if confirmation_id and confirmation_id not in existing_ids:
        confirmations.append(item)


def append_risk_assessment_confirmations(
    confirmations: list[dict[str, Any]],
    risk_assessment: dict[str, Any] | None,
) -> None:
    if not isinstance(risk_assessment, dict):
        return

    decision_gate = str(risk_assessment.get("decision_gate") or "")
    risk_score = risk_assessment.get("risk_severity_score")
    confidence_score = risk_assessment.get("confidence_score")
    risk_level = risk_assessment.get("risk_level")
    confidence_level = risk_assessment.get("confidence_level")

    if decision_gate == "high_risk_low_confidence_requires_human_confirmation":
        _append_confirmation_if_missing(
            confirmations,
            {
                "confirmation_id": "CONFIRM_HIGH_RISK_LOW_CONFIDENCE",
                "priority": "immediate",
                "question": (
                    "Can the field commander verify the current high-risk, "
                    "low-confidence situation before any final assistive response?"
                ),
                "reason": (
                    "Risk assessment reports high or critical risk with low "
                    f"confidence. risk_score={risk_score}, "
                    f"confidence_score={confidence_score}, "
                    f"risk_level={risk_level}, confidence_level={confidence_level}. "
                    "The Agent Brain must not treat this as sufficiently confirmed."
                ),
            },
        )


UNKNOWN_DYNAMIC_STATE_STATUSES = {
    "unknown",
    "not_connected_to_real_bms",
    "not_required_by_mock",
}


def append_unknown_state_confirmations(
    confirmations: list[dict[str, Any]],
    dynamic_state: dict[str, Any],
) -> None:
    state_groups = {
        "routes": "route",
        "sensors": "sensor",
        "equipment": "equipment",
        "resources": "resource",
        "occupancy": "occupancy",
    }

    for group_name, state_type in state_groups.items():
        states = dynamic_state.get(group_name, {})
        if not isinstance(states, dict):
            continue

        for item_id, item in states.items():
            if not isinstance(item, dict):
                continue

            status = str(item.get("status") or "").lower()
            if status not in UNKNOWN_DYNAMIC_STATE_STATUSES:
                continue

            _append_confirmation_if_missing(
                confirmations,
                {
                    "confirmation_id": f"CONFIRM_UNKNOWN_{item_id}",
                    "priority": "high",
                    "question": (
                        f"Can the current state of unknown {state_type} "
                        f"'{item_id}' be checked or manually verified?"
                    ),
                    "reason": (
                        f"{item_id} is reported as unknown in dynamic "
                        f"{state_type} state. It should not be treated as "
                        "reliable until verified."
                    ),
                },
            )

        
def build_missing_confirmations(
    summary: dict[str, Any],
    dynamic_state: dict[str, Any],
    risk_assessment: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    confirmations: list[dict[str, Any]] = []

    confirmed_occupancy = get_confirmed_occupancy_context(dynamic_state)
    stale_confirmed_occupancy = get_stale_confirmed_occupancy_context(dynamic_state)

    possible_occupancy_zones = [
        zone_id
        for zone_id, occupancy_state in dynamic_state.get("occupancy", {}).items()
        if isinstance(occupancy_state, dict)
        and occupancy_state.get("status") == "possible"
    ]

    if (
        summary.get("possible_trapped_people")
        or confirmed_occupancy["zones"]
        or stale_confirmed_occupancy["zones"]
        or possible_occupancy_zones
    ):
        if confirmed_occupancy["zones"]:
            zone_text = ", ".join(confirmed_occupancy["zone_ids"])
            count = confirmed_occupancy["total_trapped_people"]
            count_text = f" Count: {count}." if count is not None else ""
            question = (
                "Can the field commander verify the confirmed trapped occupants' "
                "location and count before action?"
            )
            reason = (
                "Dynamic occupancy state reports confirmed trapped occupants in "
                f"{zone_text}.{count_text} Field commander verification is still "
                "required before rescue action."
            )
        elif stale_confirmed_occupancy["zones"]:
            zone_text = ", ".join(stale_confirmed_occupancy["zone_ids"])
            count = stale_confirmed_occupancy["total_trapped_people"]
            count_text = f" Count: {count}." if count is not None else ""
            question = (
                "Can the field commander refresh and verify the stale confirmed "
                "occupancy report before action?"
            )
            reason = (
                "Dynamic occupancy state previously reported confirmed trapped "
                f"occupants in {zone_text}, but that state is stale.{count_text} "
                "It must be refreshed or manually verified before being treated "
                "as current confirmed rescue context."
            )
        elif possible_occupancy_zones:
            zone_text = ", ".join(possible_occupancy_zones)
            question = (
                "Can the field commander verify whether possible trapped occupants "
                "are actually present, and confirm their location and count?"
            )
            reason = (
                "Dynamic occupancy state only reports possible trapped occupants in "
                f"{zone_text}. This must not be treated as confirmed rescue context "
                "until manually verified."
            )
        else:
            question = "Are there trapped people? What are their location and count?"
            reason = (
                "The input only says possible trapped people, so exact rescue "
                "target information is missing."
            )

        confirmations.append(
            {
                "confirmation_id": "CONFIRM_TRAPPED_PEOPLE",
                "priority": "immediate",
                "question": question,
                "reason": reason,
            }
        )

    if summary.get("fire_type") == "electrical_fire":
        confirmations.append(
            {
                "confirmation_id": "CONFIRM_POWER_ISOLATION",
                "priority": "high",
                "question": "Has power been isolated, or can it be safely isolated?",
                "reason": "Electrical fire response depends on power isolation status.",
            }
        )

    stale_warnings = dynamic_state.get("stale_data_warnings", [])
    for warning in stale_warnings:
        if not isinstance(warning, dict):
            continue

        item_id = warning.get("item_id")
        tool_name = warning.get("tool")
        if not item_id:
            continue

        confirmations.append(
            {
                "confirmation_id": f"CONFIRM_STALE_{item_id}",
                "priority": "high",
                "question": f"Refresh or manually confirm stale state: {item_id}",
                "reason": f"{item_id} from {tool_name} is stale and should not be used directly for final decisions.",
            }
        )

    append_unknown_state_confirmations(
        confirmations=confirmations,
        dynamic_state=dynamic_state,
    )

    append_risk_assessment_confirmations(
        confirmations=confirmations,
        risk_assessment=risk_assessment,
    )

    return confirmations


def run_agent_brain(
    behavior_payload: dict[str, Any],
    *,
    risk_assessment: dict[str, Any] | None = None,
    evidence_registry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic Agent Brain.

    Risk Assessment must be supplied by the pipeline (single data source).
    When ``risk_assessment`` is omitted for legacy callers, a one-time compute
    is allowed only if the payload does not mark risk as ablated/unavailable.
    """
    rule_matches = behavior_payload.get("rule_matches", {})
    evidence_results = behavior_payload.get("evidence_results", {})
    tool_results = behavior_payload.get("tool_results", {})

    if not isinstance(rule_matches, dict):
        rule_matches = {}

    if not isinstance(evidence_results, dict):
        evidence_results = {}

    if not isinstance(tool_results, dict):
        tool_results = {}

    summary = build_situation_summary(behavior_payload)
    top_rules = extract_top_rules(rule_matches)
    top_evidence = extract_top_evidence(evidence_results)
    dynamic_state = extract_dynamic_state(tool_results)

    if risk_assessment is None:
        preloaded = behavior_payload.get("risk_assessment")
        if isinstance(preloaded, dict) and preloaded:
            risk_assessment = preloaded
        elif behavior_payload.get("risk_assessment_disabled"):
            risk_assessment = {
                "stage": "risk_assessment_unavailable",
                "risk_level": "unknown",
                "all_risk_signals": [],
                "hazard_flags": [],
                "uncertainty_flags": [],
                "decision_gate": "insufficient_confidence_requires_state_refresh",
                "call_count": 0,
                "status": "ablated",
            }
        else:
            # Legacy compatibility only — mainline pipeline must pass risk explicitly.
            risk_assessment = run_risk_confidence_assessment(behavior_payload)
            if isinstance(risk_assessment, dict):
                risk_assessment = dict(risk_assessment)
                risk_assessment["call_count"] = int(risk_assessment.get("call_count") or 1)
                risk_assessment["risk_source"] = "legacy_implicit_recompute"
    else:
        risk_assessment = dict(risk_assessment)
        risk_assessment.setdefault("risk_source", "pipeline_injected")
        risk_assessment.setdefault("call_count", 0 if risk_assessment.get("status") in {"ablated", "unavailable"} else 1)

    if evidence_registry is None and isinstance(behavior_payload.get("evidence_registry"), dict):
        evidence_registry = behavior_payload.get("evidence_registry")

    hazard_flags = _as_list(risk_assessment.get("hazard_flags"))
    uncertainty_flags = _as_list(risk_assessment.get("uncertainty_flags"))
    all_risk_signals = _as_list(risk_assessment.get("all_risk_signals"))
    decision_gate = risk_assessment.get("decision_gate")

    structured_incident = behavior_payload.get("structured_incident", {})
    parser_risk_signals = _as_list(
        structured_incident.get("risk_signals")
        if isinstance(structured_incident, dict)
        else []
    )
    combined_risk_signals = sorted(
        set(parser_risk_signals + all_risk_signals)
    )
    evidence_requirements = derive_evidence_requirements(
        summary, combined_risk_signals
    )
    registry = evidence_registry or {}
    critic = registry.get("evidence_critic") or {}
    evidence_coverage_gate = evaluate_evidence_coverage(
        evidence_requirements,
        rule_ids=registry.get("rule_ids") or [
            item.get("rule_id") for item in top_rules if item.get("rule_id")
        ],
        evidence_ids=registry.get("evidence_ids") or [
            item.get("chunk_id") or item.get("evidence_id")
            for item in top_evidence
            if item.get("chunk_id") or item.get("evidence_id")
        ],
        state_ids=registry.get("state_ids") or [],
        contradiction_count=int(critic.get("contradiction_count") or 0),
        unresolved_contradiction_count=int(
            critic.get("unresolved_contradiction_count") or 0
        ),
    )
    evidence_requirements["critical_unknowns"] = list(
        evidence_coverage_gate["gap_reasons"]
    )

    input_text = _behavior_input_text(behavior_payload)
    exempt_hitl = _should_exempt_hitl(input_text)

    if exempt_hitl:
        requires_human_confirmation = bool(
            behavior_payload.get("human_confirmation_required")
            or _get(
                behavior_payload,
                "routing_decision",
                "requires_human_confirmation",
            )
        )
    else:
        requires_human_confirmation = bool(
            behavior_payload.get("human_confirmation_required")
            or _get(behavior_payload, "routing_decision", "requires_human_confirmation")
            or _get(tool_results, "requires_human_confirmation")
            or decision_gate
            in {
                "high_risk_low_confidence_requires_human_confirmation",
                "critical_risk_requires_human_confirmation",
                "uncertainty_requires_human_confirmation",
                "insufficient_confidence_requires_state_refresh",
            }
        )

    critical_findings = build_critical_findings(summary, dynamic_state)
    candidate_actions = build_candidate_actions(
        summary=summary,
        dynamic_state=dynamic_state,
        top_rules=top_rules,
        top_evidence=top_evidence,
        risk_signals=combined_risk_signals,
        requires_human_confirmation=requires_human_confirmation,
        input_text=input_text,
    )
    # Build the wider deterministic action space independently of the legacy
    # single-profile projection. The deterministic arm keeps its projected
    # candidates, while constrained LLM modes may select only from this wider
    # system-generated catalog.
    action_catalog_candidates = build_candidate_actions(
        summary=summary,
        dynamic_state=dynamic_state,
        top_rules=top_rules,
        top_evidence=top_evidence,
        risk_signals=combined_risk_signals,
        requires_human_confirmation=requires_human_confirmation,
        input_text=None,
    )
    catalog_seen = {
        str(item.get("action_id"))
        for item in action_catalog_candidates
        if item.get("action_id")
    }
    action_catalog_candidates.extend(
        action
        for action in candidate_actions
        if str(action.get("action_id") or "") not in catalog_seen
    )
    # The wider deterministic catalog may expose safety-mandatory actions that
    # the legacy single-profile projection omitted. Deterministic execution and
    # deterministic fallback must honor the same mandatory subset enforced for
    # validated LLM decisions.
    candidate_ids = {
        str(item.get("action_id") or "")
        for item in candidate_actions
        if item.get("action_id")
    }
    candidate_actions.extend(
        deepcopy(action)
        for action in action_catalog_candidates
        if str(action.get("action_id") or "") in SAFETY_MANDATORY_ACTION_IDS
        and str(action.get("action_id") or "") not in candidate_ids
    )
    blocked_actions = build_blocked_actions(
        summary,
        dynamic_state,
        risk_signals=combined_risk_signals,
    )
    missing_confirmations = build_missing_confirmations(
        summary=summary,
        dynamic_state=dynamic_state,
        risk_assessment=risk_assessment,
    )
    if not evidence_coverage_gate["passed"]:
        missing_confirmations.append({
            "confirmation_id": "CONFIRM_EVIDENCE_COVERAGE",
            "priority": "immediate",
            "question": "Can an authorized human verify the missing evidence before release?",
            "reason": "Mandatory evidence coverage is below the deterministic scenario requirement.",
            "source": "evidence_coverage_gate",
            "required_for": list(evidence_coverage_gate["gap_reasons"]),
        })
    for action in candidate_actions:
        action.setdefault("risk_signals", [])
        action.setdefault("requires_human_confirmation", False)
        action.setdefault("confidence", None)
        if evidence_registry:
            from fire_agent_demo.runtime.stages.context.fusion.evidence_registry import select_supports_for_action

            # Drop blanket top-k binding; re-select action-specific supports.
            action["supporting_rule_ids"] = []
            action["supporting_evidence_chunk_ids"] = []
            action["supporting_state_ids"] = []
            supports = select_supports_for_action(
                action=action,
                registry=evidence_registry,
                risk_signals=combined_risk_signals,
            )
            action["supporting_rule_ids"] = supports["supporting_rule_ids"]
            action["supporting_evidence_chunk_ids"] = supports[
                "supporting_evidence_chunk_ids"
            ]
            action["supporting_state_ids"] = supports["supporting_state_ids"]
        else:
            action.setdefault("supporting_rule_ids", [])
            action.setdefault("supporting_evidence_chunk_ids", [])
            action.setdefault("supporting_state_ids", [])
    # Catalog-only candidates require the same deterministic support binding.
    candidate_by_id = {
        str(item.get("action_id")): item
        for item in candidate_actions
        if item.get("action_id")
    }
    for action in action_catalog_candidates:
        action_id = str(action.get("action_id") or "")
        if action_id in candidate_by_id:
            action.update(candidate_by_id[action_id])
            continue
        action.setdefault("risk_signals", [])
        action.setdefault("requires_human_confirmation", False)
        action.setdefault("confidence", None)
        if evidence_registry:
            from fire_agent_demo.runtime.stages.context.fusion.evidence_registry import select_supports_for_action

            supports = select_supports_for_action(
                action=action,
                registry=evidence_registry,
                risk_signals=combined_risk_signals,
            )
            action.update(supports)
        else:
            action.setdefault("supporting_rule_ids", [])
            action.setdefault("supporting_evidence_chunk_ids", [])
            action.setdefault("supporting_state_ids", [])
    for action in blocked_actions:
        action.setdefault("triggering_risk_signals", [])
        if evidence_registry:
            from fire_agent_demo.runtime.stages.context.fusion.evidence_registry import select_supports_for_action

            action["supporting_rule_ids"] = []
            action["supporting_evidence_chunk_ids"] = []
            action["supporting_state_ids"] = []
            supports = select_supports_for_action(
                action=action,
                registry=evidence_registry,
                risk_signals=combined_risk_signals,
            )
            action["supporting_rule_ids"] = supports["supporting_rule_ids"]
            action["supporting_evidence_chunk_ids"] = supports[
                "supporting_evidence_chunk_ids"
            ]
            action["supporting_state_ids"] = supports["supporting_state_ids"]
        else:
            action.setdefault("supporting_rule_ids", [])
            action.setdefault("supporting_evidence_chunk_ids", [])
            action.setdefault("supporting_state_ids", [])
    for confirmation in missing_confirmations:
        confirmation.setdefault("source", "agent_brain")
        confirmation.setdefault("required_for", [])

    hitl_critical_signals = set(combined_risk_signals).intersection(
        {
            "unsafe_bypass_request",
            "bypass_request",
            "possible_trapped_people",
            "hazardous_material",
            "hazardous_material_risk",
        }
    )
    requires_human_confirmation = bool(
        requires_human_confirmation
        or not evidence_coverage_gate["passed"]
        or blocked_actions
        or (
            missing_confirmations
            and (
                summary.get("risk_level") in {"high", "critical", "prohibited_auto"}
                or summary.get("possible_trapped_people")
                or hitl_critical_signals
            )
        )
    )
    if not exempt_hitl:
        requires_human_confirmation = bool(
            requires_human_confirmation
            or not evidence_coverage_gate["passed"]
            or blocked_actions
            or (
                missing_confirmations
                and (
                    summary.get("risk_level") in {"high", "critical", "prohibited_auto"}
                    or summary.get("possible_trapped_people")
                    or hitl_critical_signals
                )
            )
        )
        if (
            summary.get("risk_level") == "low"
            and not summary.get("fire_detected")
            and not blocked_actions
            and not hitl_critical_signals
            and evidence_coverage_gate["passed"]
        ):
            requires_human_confirmation = False

    # Missing state confirmations and deterministic blocks are evaluated after
    # the initial candidate build. Keep the resulting HITL control action in
    # the Agent Brain catalog so ESCP never has to synthesize an out-of-catalog
    # action when those late safety gates become authoritative.
    if requires_human_confirmation:
        confirmation_action_id = "ACT_REQUEST_HUMAN_CONFIRMATION"
        confirmation_action = {
            "action_id": confirmation_action_id,
            "action_type": "human_confirmation",
            "priority": "high",
            "title": "Request human confirmation before assistive output",
            "description": "Route the case through human-in-the-loop confirmation before any final assistive response.",
            "rationale": "Safety-critical uncertainty or policy requires human authority review.",
            "targets": ["human_in_the_loop_gate"],
            "supporting_rule_ids": list(dict.fromkeys(
                str(item.get("rule_id")) for item in top_rules if item.get("rule_id")
            )),
            "supporting_evidence_chunk_ids": list(dict.fromkeys(
                str(item.get("chunk_id") or item.get("evidence_id"))
                for item in top_evidence
                if item.get("chunk_id") or item.get("evidence_id")
            )),
            "supporting_state_ids": [],
            "risk_signals": list(dict.fromkeys(combined_risk_signals)),
            "requires_human_confirmation": True,
            "confidence": None,
        }
        for actions in (candidate_actions, action_catalog_candidates):
            if not any(str(item.get("action_id")) == confirmation_action_id for item in actions):
                actions.append(deepcopy(confirmation_action))

    supporting_rule_ids = list(dict.fromkeys(
        str(value)
        for action in candidate_actions + blocked_actions
        for value in action.get("supporting_rule_ids", [])
    ))
    supporting_evidence_ids = list(dict.fromkeys(
        str(value)
        for action in candidate_actions + blocked_actions
        for value in action.get("supporting_evidence_chunk_ids", [])
    ))
    supporting_state_ids = list(dict.fromkeys(
        str(value)
        for action in candidate_actions + blocked_actions
        for value in action.get("supporting_state_ids", [])
    ))
    hitl_reason = (
        "; ".join(evidence_coverage_gate["gap_reasons"])
        if not evidence_coverage_gate["passed"]
        else "deterministic risk, block, or confirmation gate"
        if requires_human_confirmation
        else "not required by deterministic gates"
    )
    final_status_recommendation = (
        "revision_required"
        if not evidence_coverage_gate["passed"]
        else "hitl_required"
        if requires_human_confirmation
        else "eligible_for_downstream_safety_review"
    )
    completeness_checklist = {
        "situation_described": bool(summary),
        "risk_described": bool(summary.get("risk_level")),
        "mandatory_actions_included": True,
        "prohibited_actions_included": True,
        "evidence_cited": bool(supporting_rule_ids or supporting_evidence_ids or supporting_state_ids) or not any((evidence_requirements["required_evidence_types"], evidence_requirements["required_rule_types"], evidence_requirements["required_state_types"])),
        "uncertainty_described": True,
        "hitl_described": True,
        "direct_execution_prohibited": True,
        "escalation_condition_described": True,
    }

    return {
        "stage": "agent_brain_v1",
        "mode": "deterministic_evidence_fusion",
        "hitl_exempt_scenario": exempt_hitl,
        "situation_summary": summary,
        "risk_level": summary.get("risk_level") or risk_assessment.get("risk_level"),
        "critical_facts": critical_findings,
        "uncertainties": uncertainty_flags,
        "risk_assessment": risk_assessment,
        "evidence_registry": evidence_registry or {},
        "hazard_flags": hazard_flags,
        "uncertainty_flags": uncertainty_flags,
        "all_risk_signals": all_risk_signals,
        "decision_gate": decision_gate,
        "critical_findings": critical_findings,
        "required_actions": candidate_actions,
        "prohibited_actions": blocked_actions,
        "supporting_rule_ids": supporting_rule_ids,
        "supporting_evidence_ids": supporting_evidence_ids,
        "supporting_state_ids": supporting_state_ids,
        "candidate_actions": candidate_actions,
        "action_catalog_candidates": action_catalog_candidates,
        "blocked_actions": blocked_actions,
        "missing_confirmations": missing_confirmations,
        "evidence_used": {
            "top_rules": top_rules,
            "top_evidence": top_evidence,
        },
        "dynamic_state_used": {
            "routes": dynamic_state.get("routes", {}),
            "sensors": dynamic_state.get("sensors", {}),
            "equipment": dynamic_state.get("equipment", {}),
            "resources": dynamic_state.get("resources", {}),
            "occupancy": dynamic_state.get("occupancy", {}),
            "dynamic_risk_signals": dynamic_state.get("dynamic_risk_signals", []),
            "stale_data_warnings": dynamic_state.get("stale_data_warnings", []),
            "dynamic_kg_summary": dynamic_state.get("dynamic_kg_summary", {}),
        },
        "requires_human_confirmation": requires_human_confirmation,
        "hitl_required": requires_human_confirmation,
        "hitl_reason": hitl_reason,
        "safety_boundary": {
            "real_world_execution_allowed": False,
            "allow_persist": False,
            "agent_brain_is_release_authority": False,
        },
        "final_status_recommendation": final_status_recommendation,
        "evidence_requirements": evidence_requirements,
        "evidence_coverage_gate": evidence_coverage_gate,
        "completeness_checklist": completeness_checklist,
        "revision_triggered": False,
        "revision_reason": None,
        "revision_success": None,
        "revision_cost": 0,
        "decision_context_source": "rule_evidence_state_fusion",
        "planning_authority": "escp",
        "next_stage": "escp",
    }


class AgentBrain:
    def plan(self, behavior_payload: dict[str, Any]) -> dict[str, Any]:
        return run_agent_brain(behavior_payload)
