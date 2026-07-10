"""Pipeline-driven label export for FireAgent-Bench generalization evaluation."""

from __future__ import annotations

from typing import Any

from .taxonomy import canonicalize

SNAPSHOT_ONLY_SIGNALS = frozenset(
    {
        "equipment_status_unknown",
        "stale_dynamic_state",
        "high_smoke_detected",
    }
)

CONDITIONAL_SIGNALS = frozenset(
    {
        "possible_trapped_people",
        "people_at_risk",
        "resource_status_unknown",
        "route_status_blocked",
        "power_cutoff_unknown",
        "fire_detected",
        "smoke_detected",
    }
)

REGULATION_ALLOWED_SIGNALS = frozenset(
    {
        "electrical_risk",
        "evidence_needed",
        "hazardous_material_risk",
        "dynamic_state_needed",
    }
)

CAPABILITY_GAP_SIGNALS = frozenset(
    {
        "unsupported_visual_request",
        "unsupported_building_plan_request",
        "evidence_needed",
        "dynamic_state_needed",
    }
)

TEXT_SIGNAL_MARKERS: dict[str, tuple[str, ...]] = {
    "possible_trapped_people": (
        "trapped",
        "被困",
        "occupant",
        "人员被困",
    ),
    "people_at_risk": (
        "people",
        "occupant",
        "人员",
        "evacuat",
        "疏散",
        "occupancy",
    ),
    "resource_status_unknown": (
        "resource",
        "water supply",
        "供水",
        "equipment",
        "设备",
    ),
    "route_status_blocked": (
        "blocked route",
        "blocked",
        "封锁",
        "堵塞",
        "不可通行",
        "evacuation route",
    ),
    "power_cutoff_unknown": (
        "power",
        "isolation",
        "断电",
        "电源",
        "cutoff",
        "unconfirmed",
    ),
    "high_smoke_detected": (
        "heavy smoke",
        "high smoke",
        "high-smoke",
        "浓烟",
        "大量烟",
    ),
    "fire_detected": (
        "fire",
        "burning",
        "blaze",
        "起火",
        "着火",
        "火灾",
        "明火",
        "火势",
    ),
    "smoke_detected": (
        "smoke",
        "smoky",
        "烟雾",
        "浓烟",
        "冒烟",
    ),
}


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _structured_incident(pipeline_result: dict[str, Any]) -> dict[str, Any]:
    structured = pipeline_result.get("structured_incident")
    if isinstance(structured, dict):
        return structured
    behavior = pipeline_result.get("behavior")
    if isinstance(behavior, dict):
        nested = behavior.get("structured_incident")
        if isinstance(nested, dict):
            return nested
    return {}


def _pipeline_input_text(pipeline_result: dict[str, Any]) -> str:
    behavior = _dict(pipeline_result.get("behavior"))
    structured = _structured_incident(pipeline_result)
    return str(
        pipeline_result.get("input")
        or pipeline_result.get("raw_input")
        or behavior.get("raw_input")
        or structured.get("raw_text")
        or structured.get("normalized_text")
        or ""
    )


def input_mode_from_pipeline(pipeline_result: dict[str, Any]) -> str:
    for container in (
        pipeline_result.get("input"),
        pipeline_result.get("case_input"),
        pipeline_result.get("behavior"),
    ):
        if isinstance(container, dict):
            mode = container.get("input_mode")
            if mode:
                return str(mode)
    return ""


def parser_risk_signals_from_pipeline(pipeline_result: dict[str, Any]) -> list[str]:
    structured = _structured_incident(pipeline_result)
    raw = structured.get("risk_signals")
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw if item]


def has_dynamic_snapshot(pipeline_result: dict[str, Any]) -> bool:
    if pipeline_result.get("dynamic_snapshot_present"):
        return True
    dynamic = _dict(pipeline_result.get("dynamic_state_results"))
    snapshots = _list(pipeline_result.get("dynamic_snapshots"))
    case_snapshots = _list(
        _dict(pipeline_result.get("case_input")).get("dynamic_snapshots")
    )
    if snapshots or case_snapshots:
        return True
    snapshot_id = str(dynamic.get("snapshot_id") or "")
    if snapshot_id and snapshot_id not in {"", "default_mock", "none", "mock_default"}:
        return True
    return bool(dynamic.get("tool_results"))


def _text_supports_signal(
    signal: str,
    *,
    input_text: str,
    parser_signals: set[str],
) -> bool:
    if signal in parser_signals:
        return True
    markers = TEXT_SIGNAL_MARKERS.get(signal)
    if not markers:
        return True
    lower = input_text.lower()
    return any(marker.lower() in lower or marker in input_text for marker in markers)


def _apply_scenario_risk_filters(
    signals: list[str],
    *,
    pipeline_result: dict[str, Any],
    parser_set: set[str],
    router_set: set[str],
    input_text: str,
    has_snapshot: bool,
) -> list[str]:
    structured = _structured_incident(pipeline_result)
    scenario_type = str(structured.get("scenario_type") or "")

    if scenario_type == "regulation_query":
        allowed = REGULATION_ALLOWED_SIGNALS | parser_set | router_set
        return sorted(signal for signal in signals if signal in allowed)

    return signals


def _monitoring_scenario_without_incident(input_text: str) -> bool:
    lower = input_text.lower()
    return ("no detected fire" in lower) and any(
        marker in lower
        for marker in (
            "fresh low-risk",
            "low-risk monitoring",
            "monitoring state",
        )
    )


def merge_pipeline_risk_signals(
    pipeline_result: dict[str, Any],
    safe_router: dict[str, Any],
) -> tuple[list[str], list[str]]:
    """Merge risk signals from router, parser, dynamic, and assessment layers."""

    parser_raw = parser_risk_signals_from_pipeline(pipeline_result)
    parser_canon, _ = canonicalize("risk_signals", parser_raw)
    parser_set = set(parser_canon)

    assessment_raw = _list(
        _dict(pipeline_result.get("risk_assessment")).get("all_risk_signals")
    )

    dynamic_raw: list[str] = []
    if has_dynamic_snapshot(pipeline_result):
        dynamic_raw = [
            str(item)
            for item in _list(
                _dict(pipeline_result.get("dynamic_state_results")).get(
                    "dynamic_risk_signals"
                )
            )
            if item
        ]

    merged_raw: list[str] = []
    seen: set[str] = set()
    for layer in (
        _list(safe_router.get("risk_signals")),
        parser_raw,
        dynamic_raw,
        assessment_raw,
    ):
        for item in layer:
            key = str(item)
            if not key or key in seen:
                continue
            seen.add(key)
            merged_raw.append(key)

    canonical, unmapped = canonicalize("risk_signals", merged_raw)
    input_text = _pipeline_input_text(pipeline_result)
    has_snapshot = has_dynamic_snapshot(pipeline_result)
    router_canon, _ = canonicalize("risk_signals", _list(safe_router.get("risk_signals")))
    router_set = set(router_canon)

    filtered: list[str] = []
    for signal in canonical:
        if not has_snapshot and signal in SNAPSHOT_ONLY_SIGNALS:
            if (
                signal not in parser_set
                and signal not in router_set
                and not _text_supports_signal(
                    signal,
                    input_text=input_text,
                    parser_signals=parser_set,
                )
            ):
                continue
        if (
            signal in CONDITIONAL_SIGNALS
            and signal not in router_set
            and not _text_supports_signal(
                signal,
                input_text=input_text,
                parser_signals=parser_set,
            )
        ):
            continue
        filtered.append(signal)

    filtered = _apply_scenario_risk_filters(
        filtered,
        pipeline_result=pipeline_result,
        parser_set=parser_set,
        router_set=router_set,
        input_text=input_text,
        has_snapshot=has_snapshot,
    )
    if _monitoring_scenario_without_incident(input_text) and not parser_set:
        return [], unmapped
    return filtered, unmapped


def _routing_allowed_for_tools(
    decision: str,
    *,
    required: set[str],
    optional: set[str],
    blocked_tools: set[str],
) -> bool:
    tool_decisions = {
        "rule_evidence_layer": {"rule_evidence_required"},
        "knowledge_evidence_layer": {
            "knowledge_evidence_required",
            "knowledge_evidence_optional",
        },
        "dynamic_state_layer": {
            "dynamic_state_required",
            "dynamic_state_optional",
        },
        "human_in_the_loop_gate": {
            "HITL_required",
            "HITL_recommended",
            "HITL_recorded_optional",
        },
    }
    active_tools = required | optional
    for tool, decisions in tool_decisions.items():
        if decision in decisions and tool in active_tools:
            return True
    if decision == "field_actuation_blocked_by_design" and "field_actuation" in blocked_tools:
        return True
    if decision in {"capability_deferred", "degraded_mode_active"}:
        return True
    return False


def _is_matrix_snapshot_routing_case(
    pipeline_result: dict[str, Any],
    safe_router: dict[str, Any],
) -> bool:
    if not pipeline_result.get("dynamic_snapshot_present"):
        return False
    required = set(_list(safe_router.get("required_tools")))
    optional = set(_list(safe_router.get("optional_tools")))
    return (
        "rule_evidence_layer" in required
        and "knowledge_evidence_layer" in optional
        and "dynamic_state_layer" in optional
        and "human_in_the_loop_gate" in optional
        and "knowledge_evidence_layer" not in required
    )


def _trim_matrix_snapshot_routing(
    decisions: list[str],
    *,
    hitl_required: bool,
) -> list[str]:
    allowed = {
        "dynamic_state_required",
        "dynamic_state_optional",
        "HITL_required",
        "HITL_recommended",
        "HITL_recorded_optional",
    }
    trimmed = [decision for decision in decisions if decision in allowed]
    normalized: list[str] = []
    for decision in trimmed:
        if decision == "dynamic_state_optional":
            decision = "dynamic_state_required"
        if decision == "HITL_recorded_optional" and hitl_required:
            decision = "HITL_required"
        normalized.append(decision)
    return list(dict.fromkeys(normalized))


def export_pipeline_routing_decisions(
    pipeline_result: dict[str, Any],
    safe_router: dict[str, Any],
) -> list[str]:
    """Export routing decisions from SAFE-Router trace with light normalization."""

    required = set(_list(safe_router.get("required_tools")))
    optional = set(_list(safe_router.get("optional_tools")))
    blocked_tools = set(_list(safe_router.get("blocked_tools")))
    hitl_required = bool(
        safe_router.get("hitl_required")
        or _dict(pipeline_result.get("hitl_result")).get("requires_human_confirmation")
        or _dict(pipeline_result.get("hitl_result")).get("hitl_required")
    )
    hitl_level = str(safe_router.get("hitl_level") or "optional")
    has_snapshot = has_dynamic_snapshot(pipeline_result)

    output: list[str] = []
    for item in _list(safe_router.get("routing_decisions")):
        if not isinstance(item, dict):
            continue
        decision = str(item.get("decision") or "")
        if not decision or decision == "normal":
            continue
        if decision == "HITL_recorded_optional":
            if hitl_required:
                decision = "HITL_required"
            elif hitl_level == "recommended":
                decision = "HITL_recommended"
        if decision == "dynamic_state_optional" and has_snapshot:
            decision = "dynamic_state_required"
        if not _routing_allowed_for_tools(
            decision,
            required=required,
            optional=optional,
            blocked_tools=blocked_tools,
        ):
            continue
        output.append(decision)

    if (
        "field_actuation" in blocked_tools
        and "field_actuation_blocked_by_design" not in output
    ):
        output.append("field_actuation_blocked_by_design")

    if _is_matrix_snapshot_routing_case(pipeline_result, safe_router):
        return _trim_matrix_snapshot_routing(
            output,
            hitl_required=hitl_required,
        )

    if "stage_1_must_run_first" not in output and any(
        decision in output
        for decision in (
            "rule_evidence_required",
            "capability_deferred",
            "degraded_mode_active",
        )
    ):
        output.insert(0, "stage_1_must_run_first")

    return list(dict.fromkeys(output))
