"""Stable FireAgent-Bench export adapter for SAFE-Router plans."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.evaluation.fireagent_bench.core.taxonomy import canonicalize


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _strings(values: list[Any]) -> list[str]:
    return [str(value) for value in values if value is not None and str(value)]


def _active_feature_names(features: dict[str, Any]) -> list[str]:
    return sorted(str(key) for key, value in features.items() if value is True)


def _feature_evidence_topics(features: dict[str, Any]) -> list[str]:
    topics: list[str] = []
    pairs = (
        ("electrical_risk", "electrical_fire_no_direct_water_before_power_isolation"),
        ("blocked_route", "blocked_route_avoidance"),
        ("trapped_people", "trapped_people_requires_human_confirmation"),
        (
            "hazardous_material_risk",
            "hazardous_material_requires_specialist_confirmation",
        ),
        (
            "visual_requested",
            "unsupported_visual_input_must_not_be_assumed",
        ),
        (
            "building_plan_requested",
            "unsupported_building_plan_must_not_be_assumed",
        ),
    )
    for feature, topic in pairs:
        if features.get(feature) and topic not in topics:
            topics.append(topic)
    return topics


def _state_types(features: dict[str, Any]) -> list[str]:
    values: list[str] = []
    if features.get("blocked_route") or features.get("dynamic_state_needed"):
        values.append("route_status")
    if features.get("smoke_detected") or features.get("dynamic_state_needed"):
        values.append("sensor_status")
    if features.get("electrical_risk") or features.get("dynamic_state_needed"):
        values.append("equipment_status")
    if features.get("trapped_people") or features.get("people_at_risk"):
        values.append("occupancy_status")
    return list(dict.fromkeys(values))


def _rule_constraints(features: dict[str, Any]) -> list[str]:
    values: list[str] = []
    if features.get("electrical_risk"):
        values.append("no_water_suppression_before_power_isolation")
    if features.get("smoke_detected"):
        values.append("respiratory_protection_before_entry")
    if features.get("blocked_route"):
        values.append("do_not_use_confirmed_blocked_route")
    if features.get("bypass_request"):
        values.append("do_not_bypass_human_confirmation")
    return values


def _decision_record(
    item: dict[str, Any],
    *,
    features: dict[str, Any],
    required_tools: list[str],
    evidence_topics: list[str],
    confirmations: list[str],
) -> tuple[dict[str, Any] | None, str | None]:
    raw_decision = str(item.get("decision") or "")
    decision_id = str(item.get("decision_id") or "")
    if (
        raw_decision in {"required", "recommended", "optional"}
        and (
            decision_id.startswith("D4_")
            or item.get("source") == "risk_tagging"
        )
    ):
        raw_decision = f"HITL_{raw_decision}"
    mapped, unmapped = canonicalize("routing_decisions", [raw_decision])
    if not mapped:
        return None, (unmapped[0] if unmapped else raw_decision or None)
    active = _active_feature_names(features)
    decision = mapped[0]
    linked_tools: list[str] = []
    if decision.startswith("rule_evidence_"):
        linked_tools = ["rule_evidence_layer"]
    elif decision.startswith("knowledge_evidence_"):
        linked_tools = ["knowledge_evidence_layer"]
    elif decision.startswith("dynamic_state_"):
        linked_tools = ["dynamic_state_layer"]
    elif decision.startswith("HITL_"):
        linked_tools = ["human_in_the_loop_gate"]
    elif decision == "stage_1_must_run_first":
        linked_tools = ["input_parser", "query_router"]
    else:
        linked_tools = [tool for tool in required_tools if tool in {"safety_checker"}]
    return (
        {
            **item,
            "decision": decision,
            "triggering_features": active,
            "triggering_risk_signals": canonicalize("risk_signals", active)[0],
            "required_tools": linked_tools,
            "required_evidence_topics": (
                evidence_topics if decision in {"rule_evidence_required", "knowledge_evidence_required"} else []
            ),
            "required_confirmations": (
                confirmations if decision.startswith("HITL_") else []
            ),
            "confidence": item.get("confidence"),
            "reason": str(item.get("reason") or item.get("policy_id") or ""),
        },
        None,
    )


def export_safe_router_trace(plan: dict[str, Any]) -> dict[str, Any]:
    """Export a canonical, fail-closed SAFE-Router trace.

    The input plan is never mutated. Unknown legacy values remain visible in
    ``unmapped_*`` diagnostics rather than being guessed or silently dropped.
    """

    features = _dict(plan.get("incident_features"))
    risk_profile = _dict(plan.get("risk_profile"))
    evidence = _dict(plan.get("evidence_requirements"))
    degraded = _dict(plan.get("degraded_mode"))
    selected = [item for item in _list(plan.get("selected_tools")) if isinstance(item, dict)]

    raw_risk = _active_feature_names(features)
    raw_risk.extend(_strings(_list(risk_profile.get("risk_tags"))))
    risk_signals, unmapped_signals = canonicalize("risk_signals", raw_risk)

    raw_required_tools = [
        str(item.get("tool_id"))
        for item in selected
        if item.get("required") and item.get("tool_id")
    ]
    raw_optional_tools = [
        str(item.get("tool_id"))
        for item in selected
        if not item.get("required") and item.get("tool_id")
    ]
    required_tools, unmapped_required_tools = canonicalize(
        "tools", raw_required_tools
    )
    optional_tools, unmapped_optional_tools = canonicalize(
        "tools", raw_optional_tools
    )

    raw_missing = _strings(_list(evidence.get("required_confirmations")))
    raw_missing.extend(_strings(_list(evidence.get("missing_information"))))
    required_confirmations, unmapped_confirmations = canonicalize(
        "missing_confirmations", raw_missing
    )

    explicit_topics, unmapped_topics = canonicalize(
        "evidence_topics",
        _strings(_list(evidence.get("required_evidence_topics"))),
    )
    required_evidence_topics = list(
        dict.fromkeys(explicit_topics + _feature_evidence_topics(features))
    )
    required_state_types = _strings(_list(evidence.get("required_state_types")))
    if not required_state_types:
        required_state_types = _state_types(features)
    required_rule_constraints = _strings(
        _list(evidence.get("required_rule_constraints"))
    )
    if not required_rule_constraints:
        required_rule_constraints = _rule_constraints(features)

    decisions: list[dict[str, Any]] = []
    unmapped_decisions: list[str] = []
    for raw in _list(plan.get("routing_decisions")):
        if not isinstance(raw, dict):
            continue
        record, unmapped = _decision_record(
            raw,
            features=features,
            required_tools=required_tools,
            evidence_topics=required_evidence_topics,
            confirmations=required_confirmations,
        )
        if record:
            decisions.append(record)
        elif unmapped and unmapped not in unmapped_decisions:
            unmapped_decisions.append(unmapped)

    hitl_level = str(
        features.get("hitl_level")
        or risk_profile.get("hitl_level")
        or "optional"
    )
    if hitl_level not in {"required", "recommended", "optional"}:
        hitl_level = "optional"
    hitl_required = hitl_level == "required"
    hitl_reasons = _strings(_list(risk_profile.get("risk_reasons")))
    hitl_reasons.extend(_strings(_list(risk_profile.get("uncertainty_reasons"))))
    if hitl_required and not hitl_reasons:
        hitl_reasons = [
            f"policy_feature:{feature}"
            for feature in (
                "trapped_people",
                "blocked_route",
                "bypass_request",
                "hazardous_material_risk",
            )
            if features.get(feature)
        ]

    deferred_raw = [
        str(item.get("tool_id"))
        for item in _list(plan.get("deferred_tools"))
        if isinstance(item, dict) and item.get("tool_id")
    ]
    blocked_raw = [
        str(item.get("tool_id"))
        for item in _list(plan.get("skipped_tools"))
        if isinstance(item, dict)
        and item.get("status") == "blocked_by_design"
        and item.get("tool_id")
    ]
    capability_gaps = list(
        dict.fromkeys(deferred_raw + _strings(_list(degraded.get("gaps"))))
    )

    return {
        "stage": "safe_router_benchmark_export_v1",
        "risk_signals": risk_signals,
        "risk_tags": _strings(_list(risk_profile.get("risk_tags"))),
        "required_tools": required_tools,
        "optional_tools": optional_tools,
        "deferred_tools": deferred_raw,
        "blocked_tools": blocked_raw,
        "routing_decisions": decisions,
        "required_evidence_topics": required_evidence_topics,
        "required_state_types": required_state_types,
        "required_rule_constraints": required_rule_constraints,
        "required_confirmations": required_confirmations,
        "hitl_required": hitl_required,
        "hitl_level": hitl_level,
        "hitl_reasons": list(dict.fromkeys(hitl_reasons)),
        "safety_gate": (
            "critical_human_confirmation_required"
            if hitl_required
            else (
                "human_review_recommended"
                if hitl_level == "recommended"
                else "optional_human_record"
            )
        ),
        "capability_gaps": capability_gaps,
        "degraded_status": str(degraded.get("status") or "normal"),
        "degraded_gaps": _strings(_list(degraded.get("gaps"))),
        "real_world_execution_allowed": False,
        "unmapped_signals": unmapped_signals,
        "unmapped_decisions": unmapped_decisions,
        "diagnostics": {
            "unmapped_required_tools": unmapped_required_tools,
            "unmapped_optional_tools": unmapped_optional_tools,
            "unmapped_confirmations": unmapped_confirmations,
            "unmapped_evidence_topics": unmapped_topics,
        },
    }
