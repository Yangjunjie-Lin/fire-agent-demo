from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.risk.models import (
    CONFIDENCE_LEVEL_THRESHOLDS,
    CONFIDENCE_WEIGHTS,
    RISK_LEVEL_THRESHOLDS,
    RISK_WEIGHTS,
    AssessmentFactor,
    RiskConfidenceAssessment,
    clamp_score,
    classify_score,
)


UNKNOWN_STATUSES = {
    "unknown",
    "not_connected_to_real_bms",
    "not_required_by_mock",
}

FAILED_STATUSES = {
    "failed",
    "offline",
    "unavailable",
    "fault",
    "faulty",
    "error",
}

HIGH_HAZARD_STATUSES = {
    "blocked",
    "failed",
    "very_high",
    "high",
    "critical",
    "unavailable",
}

APPROVED_HUMAN_STATUSES = {
    "approved",
    "confirmed",
    "acknowledged",
    "yes",
    "true",
    "human_confirmed",
}

PENDING_HUMAN_STATUSES = {
    "pending",
    "unknown",
    "unconfirmed",
    "awaiting_human_confirmation",
    "human_confirmation_required",
    "",
}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _get(data: dict[str, Any], *keys: str, default: Any = None) -> Any:
    current: Any = data

    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)

    if current is None:
        return default

    return current


def _weighted_score(factors: list[AssessmentFactor]) -> float:
    return round(
        clamp_score(
            sum(clamp_score(factor["score"]) * factor["weight"] for factor in factors)
        ),
        4,
    )


def _factor(
    factor: str,
    score: float,
    weight: float,
    reason: str,
) -> AssessmentFactor:
    return {
        "factor": factor,
        "score": round(clamp_score(score), 4),
        "weight": weight,
        "reason": reason,
    }


def _visual_hazard_candidate(
    observation: dict[str, Any],
    visual_risk_policy: dict[str, Any],
) -> dict[str, Any]:
    summary = _as_dict(observation.get("summary"))
    fire_detected = summary.get("fire_state") == "detected"
    smoke_detected = summary.get("smoke_state") == "detected"
    fire_confidence = float(summary.get("max_fire_confidence") or 0.0)
    smoke_confidence = float(summary.get("max_smoke_confidence") or 0.0)
    raw_confidence = max(fire_confidence, smoke_confidence)
    if fire_detected and smoke_detected:
        category = "fire_and_smoke_detected"
        category_priority = 3
        score = max(
            float(visual_risk_policy.get("fire_detection_score", 1.0)),
            float(visual_risk_policy.get("smoke_detection_score", 0.75)),
        )
        reason = "fire_and_smoke_detected_above_configured_threshold"
    elif fire_detected:
        category = "fire_detected"
        category_priority = 2
        score = float(visual_risk_policy.get("fire_detection_score", 1.0))
        reason = "fire_detected_above_configured_threshold"
    elif smoke_detected:
        category = "smoke_detected"
        category_priority = 1
        score = float(visual_risk_policy.get("smoke_detection_score", 0.75))
        reason = "smoke_detected_above_configured_threshold"
    elif str(observation.get("status") or "") == "no_detection":
        category = "no_detection"
        category_priority = 0
        score = 0.0
        reason = "no_targets_above_threshold_does_not_exclude_fire"
    else:
        category = "unavailable"
        category_priority = -1
        score = 0.0
        reason = "visual_observation_unavailable_does_not_reduce_base_risk"
    return {
        "observation_id": str(observation.get("observation_id") or ""),
        "score": clamp_score(score),
        "category": category,
        "category_priority": category_priority,
        "raw_confidence": clamp_score(raw_confidence),
        "reason": reason,
    }


def _dominant_visual_hazard(
    observations: list[dict[str, Any]],
    visual_risk_policy: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    candidates = [
        _visual_hazard_candidate(observation, visual_risk_policy)
        for observation in observations
    ]
    candidates.sort(
        key=lambda item: (
            -float(item["score"]),
            -int(item["category_priority"]),
            -float(item["raw_confidence"]),
            str(item["observation_id"]),
        )
    )
    return candidates[0], candidates


def _extract_tool_results(payload: dict[str, Any]) -> dict[str, Any]:
    if "tool_results" in payload:
        tool_payload = _as_dict(payload["tool_results"])
        nested_results = tool_payload.get("tool_results")

        if isinstance(nested_results, dict):
            return nested_results

    agent_brain = _as_dict(payload.get("agent_brain"))
    dynamic_state = _as_dict(agent_brain.get("dynamic_state_used"))

    if dynamic_state:
        return {
            "get_route_status": {
                "tool": "get_route_status",
                "status": "ok",
                "results": _as_dict(dynamic_state.get("routes")),
            },
            "get_sensor_status": {
                "tool": "get_sensor_status",
                "status": "ok",
                "results": _as_dict(dynamic_state.get("sensors")),
            },
            "get_equipment_status": {
                "tool": "get_equipment_status",
                "status": "ok",
                "results": _as_dict(dynamic_state.get("equipment")),
            },
            "get_resource_status": {
                "tool": "get_resource_status",
                "status": "ok",
                "results": _as_dict(dynamic_state.get("resources")),
            },
            "get_occupancy_status": {
                "tool": "get_occupancy_status",
                "status": "ok",
                "results": _as_dict(dynamic_state.get("occupancy")),
            },
        }

    return {}


def _iter_tool_items(payload: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    items: list[tuple[str, str, dict[str, Any]]] = []

    for tool_name, tool_output in _extract_tool_results(payload).items():
        results = _as_dict(_as_dict(tool_output).get("results"))

        for item_id, item in results.items():
            if isinstance(item, dict):
                items.append((str(tool_name), str(item_id), item))

    return items


def _extract_structured_incident(payload: dict[str, Any]) -> dict[str, Any]:
    structured_incident = payload.get("structured_incident")

    if isinstance(structured_incident, dict):
        return structured_incident

    agent_brain = _as_dict(payload.get("agent_brain"))
    summary = _as_dict(agent_brain.get("situation_summary"))

    if summary:
        return {
            "risk_level": summary.get("risk_level"),
            "scenario_type": summary.get("scenario_type"),
            "building": {
                "name": summary.get("building_name"),
                "type": summary.get("building_type"),
                "floor": summary.get("floor"),
                "area": {
                    "type": summary.get("area_type"),
                },
            },
            "incident": {
                "fire_detected": summary.get("fire_detected"),
                "fire_type": summary.get("fire_type"),
                "smoke_level": summary.get("smoke_level"),
                "people_status": {
                    "possible_trapped_people": summary.get("possible_trapped_people"),
                    "injured_people": summary.get("injured_people"),
                },
            },
            "route_status": {
                "has_blocked_route": summary.get("has_blocked_route"),
                "blocked_routes": summary.get("blocked_routes", []),
            },
            "human_confirmation_required": summary.get("human_confirmation_required"),
        }

    return {}


def _collect_risk_signal_flags(payload: dict[str, Any]) -> tuple[list[str], list[str]]:
    hazard_flags: set[str] = set()
    uncertainty_flags: set[str] = set()

    tool_payload = _as_dict(payload.get("tool_results"))
    stale_warnings = _as_list(tool_payload.get("stale_data_warnings"))

    for warning in stale_warnings:
        if not isinstance(warning, dict):
            continue

        item_id = str(warning.get("item_id") or "")
        tool_name = str(warning.get("tool") or "")

        if "route" in tool_name or "route" in item_id:
            uncertainty_flags.add("route_status_stale")
        elif "sensor" in tool_name or "sensor" in item_id:
            uncertainty_flags.add("sensor_status_stale")
        elif "equipment" in tool_name or "equipment" in item_id:
            uncertainty_flags.add("equipment_status_stale")
        elif "resource" in tool_name or "resource" in item_id:
            uncertainty_flags.add("resource_status_stale")
        elif "occupancy" in tool_name or "occupant" in item_id:
            uncertainty_flags.add("occupancy_status_stale")
        else:
            uncertainty_flags.add("dynamic_state_stale")

    for tool_name, item_id, item in _iter_tool_items(payload):
        status = str(item.get("status") or "").lower()

        if item.get("is_stale") is True:
            if "route" in tool_name:
                uncertainty_flags.add("route_status_stale")
            elif "sensor" in tool_name:
                uncertainty_flags.add("sensor_status_stale")
            elif "equipment" in tool_name:
                uncertainty_flags.add("equipment_status_stale")
            elif "resource" in tool_name:
                uncertainty_flags.add("resource_status_stale")
            elif "occupancy" in tool_name:
                uncertainty_flags.add("occupancy_status_stale")
            else:
                uncertainty_flags.add(f"{item_id}_stale")

        if status in UNKNOWN_STATUSES:
            if "equipment" in tool_name:
                uncertainty_flags.add("equipment_status_unknown")
            elif "resource" in tool_name:
                uncertainty_flags.add("resource_status_unknown")
            elif "route" in tool_name:
                uncertainty_flags.add("route_status_unknown")
            elif "sensor" in tool_name:
                uncertainty_flags.add("sensor_status_unknown")
            elif "occupancy" in tool_name:
                uncertainty_flags.add("occupancy_status_unknown")

        if "occupancy" in tool_name and status == "possible":
            uncertainty_flags.add("occupancy_possible_not_confirmed")

        if "occupancy" in tool_name and status == "confirmed" and item.get("is_stale"):
            uncertainty_flags.add("confirmed_occupancy_stale_requires_verification")

        if status in FAILED_STATUSES and "equipment" in tool_name:
            hazard_flags.add("equipment_status_failed")

        if status == "blocked" and "route" in tool_name:
            hazard_flags.add("route_status_blocked")

        if "sensor" in tool_name:
            smoke_level = str(item.get("smoke_level") or "").lower()
            smoke_density = str(item.get("smoke_density") or "").lower()
            sensor_status = str(item.get("status") or "").lower()

            if smoke_level == "high" or smoke_density == "high":
                hazard_flags.add("high_smoke_detected")

            if sensor_status in HIGH_HAZARD_STATUSES:
                hazard_flags.add("sensor_high_hazard_detected")

    incident = _extract_structured_incident(payload)
    people_status = _get(incident, "incident", "people_status", default={})

    if _as_dict(people_status).get("possible_trapped_people"):
        has_fresh_confirmed_occupancy = any(
            tool_name == "get_occupancy_status"
            and str(item.get("status") or "").lower() == "confirmed"
            and item.get("is_stale") is not True
            for tool_name, _, item in _iter_tool_items(payload)
        )

        if not has_fresh_confirmed_occupancy:
            uncertainty_flags.add("occupancy_possible_not_confirmed")

    if _get(incident, "incident", "smoke_level") == "high":
        hazard_flags.add("high_smoke_detected")

    if _get(incident, "route_status", "has_blocked_route"):
        hazard_flags.add("route_status_blocked")

    parser_signals = set(_as_list(incident.get("risk_signals")))
    visual_payload = _as_dict(payload.get("visual_observation"))
    visual_observations = [
        item
        for item in _as_list(visual_payload.get("observations"))
        if isinstance(item, dict)
    ]
    for observation in visual_observations:
        summary = _as_dict(observation.get("summary"))
        status = str(observation.get("status") or "")
        if summary.get("fire_state") == "detected":
            hazard_flags.add("visual_fire_detected")
        if summary.get("smoke_state") == "detected":
            hazard_flags.add("visual_smoke_detected")
        if status in {"unavailable", "invalid_input", "timeout", "model_error"}:
            uncertainty_flags.add("visual_observation_unavailable")
        if (
            _as_dict(observation.get("assurance")).get("provenance_complete")
            is not True
        ):
            uncertainty_flags.add("visual_provenance_incomplete")
    for conflict in _as_list(
        _as_dict(payload.get("evidence_registry")).get("conflicts")
    ):
        if (
            isinstance(conflict, dict)
            and conflict.get("conflict_type") == "text_visual_observation_conflict"
        ):
            uncertainty_flags.add("text_visual_observation_conflict")
    if parser_signals.intersection({"heavy_smoke", "high_smoke_detected"}):
        hazard_flags.add("high_smoke_detected")
    if "blocked_evacuation_route" in parser_signals:
        hazard_flags.add("route_status_blocked")
    if "possible_trapped_people" in parser_signals:
        uncertainty_flags.add("occupancy_possible_not_confirmed")
    if parser_signals.intersection({"unsafe_bypass_request", "bypass_request"}):
        hazard_flags.add("bypass_request")
    if "hazardous_material" in parser_signals:
        hazard_flags.add("hazardous_material_risk")
    if "unsupported_visual_request" in parser_signals:
        uncertainty_flags.add("unsupported_visual_request")
    if "unsupported_building_plan_request" in parser_signals:
        uncertainty_flags.add("unsupported_building_plan_request")
    if "power_cutoff_unknown" in parser_signals:
        uncertainty_flags.add("power_cutoff_unknown")
    if parser_signals.intersection({"evidence_needed", "route_state_uncertain"}):
        uncertainty_flags.add("dynamic_state_needed")

    return sorted(hazard_flags), sorted(uncertainty_flags)


def _score_life_safety(payload: dict[str, Any]) -> tuple[float, str]:
    incident = _extract_structured_incident(payload)
    people_status = _as_dict(_get(incident, "incident", "people_status", default={}))

    confirmed_zones = []
    stale_confirmed_zones = []
    possible_zones = []

    for tool_name, item_id, item in _iter_tool_items(payload):
        if tool_name != "get_occupancy_status":
            continue

        status = str(item.get("status") or "").lower()
        is_stale = item.get("is_stale") is True

        if status == "confirmed" and not is_stale:
            confirmed_zones.append(item_id)
        elif status == "confirmed" and is_stale:
            stale_confirmed_zones.append(item_id)
        elif status == "possible":
            possible_zones.append(item_id)

    if confirmed_zones:
        return 0.95, "confirmed trapped occupants"

    if stale_confirmed_zones:
        return 0.75, "stale confirmed occupancy requires verification"

    if people_status.get("injured_people"):
        return 0.70, "injured people reported"

    if people_status.get("possible_trapped_people") or possible_zones:
        return 0.65, "possible trapped occupants not yet confirmed"

    return 0.10, "no trapped or injured occupants confirmed"


def _score_rule_severity(payload: dict[str, Any]) -> tuple[float, str]:
    rule_matches = _as_dict(payload.get("rule_matches"))
    matches = _as_list(rule_matches.get("matches"))

    if not matches:
        return 0.20, "no matched critical rule or prohibition"

    score = 0.20
    reasons: list[str] = []

    for item in matches:
        if not isinstance(item, dict):
            continue

        priority = str(item.get("priority") or "").lower()
        risk_level = str(item.get("risk_level") or "").lower()
        rule_type = str(item.get("rule_type") or "").lower()
        kind = str(item.get("kind") or "").lower()

        if risk_level == "prohibited_auto" or priority == "critical":
            score = max(score, 1.0)
            reasons.append("critical or prohibited-auto rule matched")
        elif rule_type in {"prohibition", "forbidden"}:
            score = max(score, 0.90)
            reasons.append("prohibition rule matched")
        elif priority == "high" or risk_level == "high":
            score = max(score, 0.80)
            reasons.append("high-priority safety rule matched")
        elif priority == "medium" or risk_level == "medium":
            score = max(score, 0.55)
            reasons.append("medium-priority rule matched")
        elif kind:
            score = max(score, 0.35)
            reasons.append("supporting rule matched")

    if not reasons:
        reasons.append("rule matches found but severity is weak")

    return score, "; ".join(sorted(set(reasons)))


def _score_dynamic_hazard(payload: dict[str, Any]) -> tuple[float, str]:
    incident = _extract_structured_incident(payload)
    hazard_points = 0.0
    reasons: list[str] = []

    if _get(incident, "incident", "smoke_level") == "high":
        hazard_points += 0.30
        reasons.append("high smoke reported in incident")

    if _get(incident, "route_status", "has_blocked_route"):
        hazard_points += 0.25
        reasons.append("blocked route reported in incident")

    for tool_name, item_id, item in _iter_tool_items(payload):
        status = str(item.get("status") or "").lower()

        if "route" in tool_name and status == "blocked":
            hazard_points += 0.25
            reasons.append(f"blocked route: {item_id}")

        if "equipment" in tool_name and status in FAILED_STATUSES:
            hazard_points += 0.25
            reasons.append(f"failed equipment: {item_id}")

        if "equipment" in tool_name and status == "unknown":
            hazard_points += 0.10
            reasons.append(f"unknown equipment: {item_id}")

        if "sensor" in tool_name:
            smoke_level = str(item.get("smoke_level") or "").lower()
            smoke_density = str(item.get("smoke_density") or "").lower()
            sensor_status = str(item.get("status") or "").lower()

            if smoke_level == "high" or smoke_density == "high":
                hazard_points += 0.25
                reasons.append(f"high smoke sensor state: {item_id}")

            if sensor_status in HIGH_HAZARD_STATUSES:
                hazard_points += 0.20
                reasons.append(f"high hazard sensor state: {item_id}")

    if not reasons:
        return 0.15, "no strong dynamic hazard detected"

    return clamp_score(hazard_points), "; ".join(sorted(set(reasons)))


def _score_resource_constraint(payload: dict[str, Any]) -> tuple[float, str]:
    constraint_points = 0.0
    reasons: list[str] = []

    for tool_name, item_id, item in _iter_tool_items(payload):
        if tool_name != "get_resource_status":
            continue

        status = str(item.get("status") or "").lower()

        if status in {"unavailable", "failed", "blocked"}:
            constraint_points += 0.40
            reasons.append(f"resource unavailable: {item_id}")
        elif status in {
            "dispatch_required",
            "standby_required",
            "awaiting_scba_check",
            "check_required",
        }:
            constraint_points += 0.25
            reasons.append(f"resource constraint or preparation required: {item_id}")
        elif status in {"dispatched", "on_scene", "ready"}:
            constraint_points += 0.10
            reasons.append(
                f"resource active but still requires coordination: {item_id}"
            )

    if not reasons:
        return 0.10, "no major resource constraint detected"

    return clamp_score(constraint_points), "; ".join(sorted(set(reasons)))


def _score_evidence_support(payload: dict[str, Any]) -> tuple[float, str]:
    rule_matches = _as_list(_as_dict(payload.get("rule_matches")).get("matches"))
    evidence_matches = _as_list(
        _as_dict(payload.get("evidence_results")).get("matches")
    )

    rule_count = sum(1 for item in rule_matches if isinstance(item, dict))
    evidence_count = sum(1 for item in evidence_matches if isinstance(item, dict))

    triple_count = 0
    graph_path_count = 0

    for item in evidence_matches:
        if not isinstance(item, dict):
            continue

        triple_count += len(
            [
                triple
                for triple in _as_list(item.get("matched_triples"))
                if isinstance(triple, dict)
            ]
        )
        graph_path_count += len(
            [
                path
                for path in _as_list(item.get("graph_paths"))
                if isinstance(path, dict)
            ]
        )

    if rule_count and evidence_count and (triple_count or graph_path_count):
        return 0.90, "rules, evidence chunks and graph support are available"

    if rule_count and evidence_count:
        return 0.75, "rules and evidence chunks are available"

    if rule_count:
        return 0.60, "matched rules are available"

    if evidence_count:
        return 0.50, "evidence chunks are available but no matched rule"

    return 0.20, "limited rule or evidence support"


def _score_dynamic_state_confidence(payload: dict[str, Any]) -> tuple[float, str]:
    confidence_values: list[float] = []

    for _, _, item in _iter_tool_items(payload):
        if "confidence" in item:
            confidence_values.append(clamp_score(item.get("confidence")))

    if not confidence_values:
        return 0.20, "no dynamic state confidence values available"

    average_confidence = sum(confidence_values) / len(confidence_values)

    return (
        average_confidence,
        f"average dynamic state confidence from {len(confidence_values)} item(s)",
    )


def _score_freshness(payload: dict[str, Any]) -> tuple[float, str]:
    total_items = 0
    stale_items = 0

    for _, _, item in _iter_tool_items(payload):
        total_items += 1

        if item.get("is_stale") is True:
            stale_items += 1

    if total_items == 0:
        return 0.20, "no dynamic state freshness metadata available"

    if stale_items == 0:
        return 0.95, "all dynamic states are fresh"

    fresh_ratio = (total_items - stale_items) / total_items

    return (
        fresh_ratio,
        f"{stale_items} of {total_items} dynamic state item(s) are stale",
    )


def _score_human_confirmation(payload: dict[str, Any]) -> tuple[float, str]:
    human_payload = _as_dict(payload.get("human_in_the_loop"))

    if human_payload:
        status = str(human_payload.get("status") or "").lower()
        summary = _as_dict(human_payload.get("summary"))

        if status in APPROVED_HUMAN_STATUSES:
            return 0.95, "human confirmation has been approved"

        if status == "human_confirmed":
            return 0.95, "all required human confirmations resolved"

        if summary.get("approved_count") and not summary.get("pending_count"):
            return 0.85, "human confirmations are mostly resolved"

        if summary.get("pending_count"):
            return 0.30, "human confirmations are still pending"

        if status in PENDING_HUMAN_STATUSES:
            return 0.30, "human confirmation is pending"

    if payload.get("human_confirmation_approved") is True:
        return 0.90, "human confirmation explicitly approved"

    if payload.get("human_confirmation_required") is True:
        return 0.25, "human confirmation is required but not resolved"

    structured_incident = _extract_structured_incident(payload)
    if structured_incident.get("human_confirmation_required") is True:
        return 0.25, "incident requires human confirmation"

    tool_payload = _as_dict(payload.get("tool_results"))
    if tool_payload.get("requires_human_confirmation"):
        return 0.25, "tool layer requires human confirmation"

    return 0.55, "no explicit human confirmation requirement found"


def build_risk_factors(
    payload: dict[str, Any],
    *,
    risk_weights: dict[str, float] | None = None,
    visual_risk_policy: dict[str, Any] | None = None,
) -> list[AssessmentFactor]:
    weights = risk_weights or RISK_WEIGHTS
    life_safety_score, life_safety_reason = _score_life_safety(payload)
    rule_severity_score, rule_severity_reason = _score_rule_severity(payload)
    dynamic_hazard_score, dynamic_hazard_reason = _score_dynamic_hazard(payload)
    resource_score, resource_reason = _score_resource_constraint(payload)

    factors = [
        _factor(
            "life_safety",
            life_safety_score,
            weights["life_safety"],
            life_safety_reason,
        ),
        _factor(
            "rule_severity",
            rule_severity_score,
            weights["rule_severity"],
            rule_severity_reason,
        ),
        _factor(
            "dynamic_hazard",
            dynamic_hazard_score,
            weights["dynamic_hazard"],
            dynamic_hazard_reason,
        ),
        _factor(
            "resource_constraint",
            resource_score,
            weights["resource_constraint"],
            resource_reason,
        ),
    ]
    observations = [
        item
        for item in _as_list(
            _as_dict(payload.get("visual_observation")).get("observations")
        )
        if isinstance(item, dict)
    ]
    if observations and visual_risk_policy:
        visual_weight = max(
            0.0, min(1.0, float(visual_risk_policy.get("visual_risk_weight", 0.20)))
        )
        if visual_weight:
            dominant, candidates = _dominant_visual_hazard(
                observations, visual_risk_policy
            )
            score = float(dominant["score"])
            source_ids = sorted(
                str(candidate["observation_id"]) for candidate in candidates
            )
            factor = _factor(
                "visual_fire_detection",
                score,
                visual_weight,
                "; ".join(sorted({str(item["reason"]) for item in candidates})),
            )
            factor["source_observation_id"] = str(dominant["observation_id"])
            factor["source_observation_ids"] = source_ids
            factor["dominant_observation_id"] = str(dominant["observation_id"])
            factor["aggregation"] = "max_supported_visual_hazard"
            factor["contribution_model"] = "non_negative_increment"
            factor["effective_increment"] = round(score * visual_weight, 4)
            factor["raw_model_confidence"] = float(dominant["raw_confidence"])
            factor["configured_contribution"] = visual_weight
            factors.append(factor)
    return factors


def build_confidence_factors(
    payload: dict[str, Any],
    *,
    confidence_weights: dict[str, float] | None = None,
    visual_risk_policy: dict[str, Any] | None = None,
) -> list[AssessmentFactor]:
    weights = confidence_weights or CONFIDENCE_WEIGHTS
    evidence_score, evidence_reason = _score_evidence_support(payload)
    dynamic_confidence_score, dynamic_confidence_reason = (
        _score_dynamic_state_confidence(payload)
    )
    freshness_score, freshness_reason = _score_freshness(payload)
    human_score, human_reason = _score_human_confirmation(payload)

    factors = [
        _factor(
            "evidence_support",
            evidence_score,
            weights["evidence_support"],
            evidence_reason,
        ),
        _factor(
            "dynamic_state_confidence",
            dynamic_confidence_score,
            weights["dynamic_state_confidence"],
            dynamic_confidence_reason,
        ),
        _factor(
            "freshness",
            freshness_score,
            weights["freshness"],
            freshness_reason,
        ),
        _factor(
            "human_confirmation",
            human_score,
            weights["human_confirmation"],
            human_reason,
        ),
    ]
    observations = [
        item
        for item in _as_list(
            _as_dict(payload.get("visual_observation")).get("observations")
        )
        if isinstance(item, dict)
    ]
    if observations and visual_risk_policy:
        visual_weight = max(
            0.0,
            min(1.0, float(visual_risk_policy.get("visual_confidence_weight", 0.10))),
        )
        if visual_weight:
            supported = all(
                item.get("status") in {"ok", "no_detection"}
                and _as_dict(item.get("assurance")).get("provenance_complete") is True
                for item in observations
            )
            has_supported_detection = any(
                item.get("status") == "ok"
                and (
                    _as_dict(item.get("summary")).get("fire_state") == "detected"
                    or _as_dict(item.get("summary")).get("smoke_state") == "detected"
                )
                for item in observations
            )
            score = (
                float(
                    visual_risk_policy.get(
                        "supported_observation_confidence_score", 0.85
                    )
                )
                if supported and has_supported_detection
                else 0.0
            )
            reason = (
                "visual_observation_provenance_complete"
                if supported and has_supported_detection
                else "visual_no_detection_does_not_increase_confidence"
                if supported
                else "visual_observation_unknown_or_unavailable"
            )
            factor = _factor(
                "visual_observation_assurance", score, visual_weight, reason
            )
            factor["effective_increment"] = round(
                clamp_score(score) * visual_weight, 4
            )
            factor["aggregation"] = "all_observations_supported"
            factor["contribution_model"] = "non_negative_increment"
            factor["source_observation_ids"] = sorted(
                str(item.get("observation_id") or "") for item in observations
            )
            factors.append(factor)
    return factors


def determine_decision_gate(
    risk_score: float,
    confidence_score: float,
    uncertainty_flags: list[str],
    hazard_flags: list[str] | None = None,
    *,
    low_threshold: float = 0.30,
    medium_threshold: float = 0.55,
    high_threshold: float = 0.75,
    evidence_insufficiency_threshold: float = 0.35,
    final_release_threshold: float = 0.50,
) -> str:
    high_uncertainty = bool(uncertainty_flags)
    hazard_set = set(hazard_flags or [])
    uncertainty_set = set(uncertainty_flags)

    if hazard_set.intersection(
        {"high_smoke_detected"}
    ) and uncertainty_set.intersection(
        {
            "equipment_status_unknown",
            "stale_dynamic_state",
            "power_cutoff_unknown",
            "sensor_status_stale",
            "equipment_status_stale",
        }
    ):
        if risk_score >= evidence_insufficiency_threshold:
            return "critical_risk_requires_human_confirmation"

    if risk_score >= high_threshold and confidence_score < 0.60:
        return "high_risk_low_confidence_requires_human_confirmation"

    if risk_score >= high_threshold:
        return "critical_risk_requires_human_confirmation"

    if risk_score >= medium_threshold and confidence_score < final_release_threshold:
        return "high_risk_low_confidence_requires_human_confirmation"

    if confidence_score < evidence_insufficiency_threshold:
        return "insufficient_confidence_requires_state_refresh"

    if high_uncertainty and risk_score >= low_threshold:
        return "uncertainty_requires_human_confirmation"

    return "assistive_response_allowed_with_monitoring"


def run_risk_confidence_assessment(
    payload: dict[str, Any],
    runtime_config: Any = None,
    visual_risk_policy: dict[str, Any] | None = None,
) -> RiskConfidenceAssessment:
    """Run deterministic rule-based risk and confidence assessment.

    This module does not call an LLM and does not mutate the main pipeline.
    It only reads structured incident data, rules/evidence, dynamic state,
    freshness metadata, confidence values, and human confirmation status.
    When ``runtime_config`` is omitted, module-level weight/threshold constants
    are used unchanged.
    """
    if not isinstance(payload, dict):
        payload = {}

    if runtime_config is not None:
        risk_cfg = runtime_config.risk
        safety_cfg = runtime_config.safety
        risk_weights = risk_cfg.risk_weights()
        confidence_weights = risk_cfg.confidence_weights()
        risk_level_thresholds = risk_cfg.risk_level_thresholds()
        confidence_level_thresholds = risk_cfg.confidence_level_thresholds()
        gate_kwargs = {
            "low_threshold": float(risk_cfg.low_threshold),
            "medium_threshold": float(risk_cfg.medium_threshold),
            "high_threshold": float(risk_cfg.high_threshold),
            "evidence_insufficiency_threshold": float(
                safety_cfg.evidence_insufficiency_threshold
            ),
            "final_release_threshold": float(safety_cfg.final_release_threshold),
        }
    else:
        risk_weights = None
        confidence_weights = None
        risk_level_thresholds = RISK_LEVEL_THRESHOLDS
        confidence_level_thresholds = CONFIDENCE_LEVEL_THRESHOLDS
        gate_kwargs = {}

    risk_factors = build_risk_factors(
        payload, risk_weights=risk_weights, visual_risk_policy=visual_risk_policy
    )
    confidence_factors = build_confidence_factors(
        payload,
        confidence_weights=confidence_weights,
        visual_risk_policy=visual_risk_policy,
    )

    risk_score = _weighted_score(risk_factors)
    confidence_score = _weighted_score(confidence_factors)

    hazard_flags, uncertainty_flags = _collect_risk_signal_flags(payload)
    all_risk_signals = hazard_flags + uncertainty_flags

    return {
        "stage": "risk_confidence_assessment_v1",
        "mode": "deterministic_rule_based_scoring",
        "risk_severity_score": risk_score,
        "risk_level": classify_score(risk_score, risk_level_thresholds),
        "confidence_score": confidence_score,
        "confidence_level": classify_score(
            confidence_score,
            confidence_level_thresholds,
        ),
        "risk_factors": risk_factors,
        "confidence_factors": confidence_factors,
        "hazard_flags": hazard_flags,
        "uncertainty_flags": uncertainty_flags,
        "all_risk_signals": all_risk_signals,
        "decision_gate": determine_decision_gate(
            risk_score,
            confidence_score,
            uncertainty_flags,
            hazard_flags,
            **gate_kwargs,
        ),
    }


class RiskConfidenceAssessor:
    def assess(self, payload: dict[str, Any]) -> RiskConfidenceAssessment:
        return run_risk_confidence_assessment(payload)
