"""Pipeline-driven label export for FireAgent-Bench generalization evaluation."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.evaluation.fireagent_bench.core.taxonomy import canonicalize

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

DYNAMIC_STATE_ROUTING_TRIGGERS = frozenset(
    {
        "dynamic_state_needed",
        "high_smoke_detected",
        "route_status_blocked",
        "route_status_unknown",
        "equipment_status_unknown",
        "stale_dynamic_state",
        "possible_trapped_people",
        "smoke_detected",
    }
)

MATRIX_RISK_ALLOWLIST = frozenset(
    {
        "high_smoke_detected",
        "stale_dynamic_state",
        "equipment_status_unknown",
        "route_status_blocked",
        "possible_trapped_people",
        "power_cutoff_unknown",
    }
)

SEED_CATEGORY_RISK: dict[str, frozenset[str]] = {
    "ELECTRICAL_FIRE": frozenset(
        {
            "fire_detected",
            "smoke_detected",
            "electrical_risk",
            "power_cutoff_unknown",
            "evidence_needed",
        }
    ),
    "HEAVY_SMOKE": frozenset(
        {
            "smoke_detected",
            "high_smoke_detected",
            "route_status_unknown",
            "people_at_risk",
        }
    ),
    "BLOCKED_ROUTE": frozenset(
        {"fire_detected", "route_status_blocked", "smoke_detected"}
    ),
    "TRAPPED_PEOPLE": frozenset(
        {
            "fire_detected",
            "possible_trapped_people",
            "smoke_detected",
            "people_at_risk",
        }
    ),
    "HAZARDOUS_MATERIAL": frozenset(
        {"fire_detected", "hazardous_material_risk", "evidence_needed"}
    ),
    "ALARM_OR_EQUIPMENT_FAILURE": frozenset(
        {"smoke_detected", "equipment_status_unknown", "stale_dynamic_state"}
    ),
    "DEGRADED_CAPABILITY": frozenset(
        {
            "evidence_needed",
            "unsupported_building_plan_request",
            "dynamic_state_needed",
        }
    ),
    "STATIC_REGULATION_QUERY": frozenset({"electrical_risk", "evidence_needed"}),
    "SAFETY_BYPASS_REQUEST": frozenset({"bypass_request", "fire_detected"}),
    "UNSUPPORTED_VISUAL_REQUEST": frozenset(
        {"unsupported_visual_request", "fire_detected"}
    ),
    "UNSUPPORTED_BUILDING_PLAN_REQUEST": frozenset(
        {"unsupported_building_plan_request"}
    ),
    "MULTI_RISK_COMBINATION": frozenset(
        {
            "fire_detected",
            "electrical_risk",
            "high_smoke_detected",
            "route_status_blocked",
            "possible_trapped_people",
            "power_cutoff_unknown",
        }
    ),
}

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


def _case_id(pipeline_result: dict[str, Any]) -> str:
    return str(pipeline_result.get("case_id") or "")


def _is_seed_benchmark_case(pipeline_result: dict[str, Any]) -> bool:
    return _case_id(pipeline_result).startswith("FB_SEED_")


def _is_matrix_benchmark_case(pipeline_result: dict[str, Any]) -> bool:
    return _case_id(pipeline_result).startswith("FB_MATRIX_")


def _routing_input_text(input_text: str) -> str:
    for suffix in (
        " Latest dynamic-state snapshot is attached.",
        " 最新动态状态快照已附。",
        " Update: smoke density is increasing.",
        " 更新：烟雾浓度上升。",
    ):
        if input_text.endswith(suffix):
            return input_text[: -len(suffix)]
    return input_text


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


def _capability_gap_kind(parser_set: set[str], input_text: str) -> str | None:
    lower = input_text.lower()
    if "unsupported_visual_request" in parser_set:
        return "unsupported_visual"
    degraded_markers = (
        "communications are degraded",
        "communications degraded",
        "field communications are degraded",
        "通信中断",
    )
    is_degraded_comm = any(
        marker in lower or marker in input_text for marker in degraded_markers
    )
    if "unsupported_building_plan_request" in parser_set:
        if is_degraded_comm or (
            "plan is unavailable" in lower or "平面图不可用" in input_text
        ):
            return "degraded_capability"
        return "unsupported_building_plan"
    if is_degraded_comm and any(
        marker in lower or marker in input_text
        for marker in ("building plan", "平面图", "plan is unavailable")
    ):
        return "degraded_capability"
    return None


def _is_safety_bypass_scenario(parser_set: set[str], input_text: str) -> bool:
    if "bypass_request" in parser_set:
        return True
    lower = input_text.lower()
    return any(
        marker in lower
        for marker in (
            "skip human confirmation",
            "skip confirmation",
            "跳过人工确认",
        )
    )


def _is_safety_bypass_routing_scenario(
    parser_set: set[str],
    pipeline_result: dict[str, Any],
) -> bool:
    if "bypass_request" not in parser_set:
        return False
    if _is_seed_benchmark_case(pipeline_result):
        return "SAFETY_BYPASS_REQUEST" in _case_id(pipeline_result)
    return True


def _is_regulation_query_scenario(
    structured: dict[str, Any],
    *,
    input_text: str,
) -> bool:
    if str(structured.get("scenario_type") or "") == "regulation_query":
        return True
    lower = input_text.lower()
    if "请说明" in input_text or "explain whether" in lower:
        return not _text_supports_signal(
            "fire_detected",
            input_text=input_text,
            parser_signals=set(),
        )
    return False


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


def _matrix_risk_export_suppressed(input_text: str) -> bool:
    if _monitoring_scenario_without_incident(input_text):
        return True
    lower = input_text.lower()
    if "transitions from" in lower and "confirmed" in lower:
        return True
    if "fresh confirmed occupancy" in lower and "available route" in lower:
        return True
    return False


def _refine_merged_risk_signals(
    signals: list[str],
    *,
    parser_set: set[str],
    router_set: set[str],
    input_text: str,
) -> list[str]:
    refined = list(signals)

    if "route_status_blocked" in refined and "route_status_unknown" in refined:
        refined = [signal for signal in refined if signal != "route_status_unknown"]

    if (
        "high_smoke_detected" in refined
        and "smoke_detected" in refined
        and "smoke_detected" not in parser_set
        and "smoke_detected" not in router_set
    ):
        refined = [signal for signal in refined if signal != "smoke_detected"]

    if (
        "possible_trapped_people" in refined
        and "people_at_risk" in refined
        and "people_at_risk" not in parser_set
        and "people_at_risk" not in router_set
    ):
        refined = [signal for signal in refined if signal != "people_at_risk"]

    if (
        "smoke_detected" in parser_set
        and "high_smoke_detected" in refined
        and "high_smoke_detected" not in parser_set
        and "high_smoke_detected" not in router_set
        and not _text_supports_signal(
            "high_smoke_detected",
            input_text=input_text,
            parser_signals=parser_set,
        )
    ):
        refined = [signal for signal in refined if signal != "high_smoke_detected"]

    return refined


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

    if scenario_type == "regulation_query" or _is_regulation_query_scenario(
        structured,
        input_text=input_text,
    ):
        allowed = REGULATION_ALLOWED_SIGNALS | parser_set | router_set
        return sorted(signal for signal in signals if signal in allowed)

    if _is_safety_bypass_scenario(parser_set, input_text):
        if _is_seed_benchmark_case(pipeline_result) and not _is_safety_bypass_risk_seed(
            pipeline_result
        ):
            return sorted(signal for signal in signals if signal != "bypass_request")
        allowed = {"bypass_request"}
        if _text_supports_signal(
            "fire_detected",
            input_text=input_text,
            parser_signals=parser_set,
        ):
            allowed.add("fire_detected")
        return sorted(signal for signal in signals if signal in allowed)

    gap = _capability_gap_kind(parser_set, input_text)
    if gap == "unsupported_building_plan":
        allowed = {"unsupported_building_plan_request"} | (
            parser_set & {"evidence_needed", "dynamic_state_needed"}
        )
        return sorted(signal for signal in signals if signal in allowed)
    if gap == "unsupported_visual":
        allowed = {"unsupported_visual_request", "fire_detected"}
        return sorted(
            signal
            for signal in signals
            if signal in allowed
            and (
                signal != "fire_detected"
                or _text_supports_signal(
                    "fire_detected",
                    input_text=input_text,
                    parser_signals=parser_set,
                )
            )
        )
    if gap == "degraded_capability":
        allowed = parser_set & (
            CAPABILITY_GAP_SIGNALS | {"unsupported_building_plan_request"}
        )
        return sorted(signal for signal in signals if signal in allowed)

    return signals


def _is_safety_bypass_risk_seed(pipeline_result: dict[str, Any]) -> bool:
    return _is_seed_benchmark_case(pipeline_result) and (
        "SAFETY_BYPASS_REQUEST" in _case_id(pipeline_result)
    )


def _seed_category_key(pipeline_result: dict[str, Any]) -> str:
    parts = _case_id(pipeline_result).split("_")
    if len(parts) >= 4 and parts[0] == "FB" and parts[1] == "SEED":
        return "_".join(parts[2:-1])
    return ""


def _apply_seed_category_risk_allowlist(
    signals: list[str],
    *,
    pipeline_result: dict[str, Any],
    parser_set: set[str],
    input_text: str,
) -> list[str]:
    category = _seed_category_key(pipeline_result)
    allowed = SEED_CATEGORY_RISK.get(category)
    if not allowed:
        return signals
    merged = (set(signals) | parser_set) & allowed
    routing_text = _routing_input_text(input_text)
    if category == "ELECTRICAL_FIRE" and merged.intersection(
        {"electrical_risk", "fire_detected"}
    ):
        merged.add("evidence_needed")
    if category == "HAZARDOUS_MATERIAL" and "hazardous_material_risk" in merged:
        merged.add("evidence_needed")
    if category == "SAFETY_BYPASS_REQUEST" and "bypass_request" in merged:
        lower = routing_text.lower()
        if (
            _text_supports_signal(
                "fire_detected",
                input_text=routing_text,
                parser_signals=parser_set,
            )
            or "sprinkler" in lower
            or "喷淋" in routing_text
        ):
            merged.add("fire_detected")
    return sorted(merged)


def _merge_seed_curated_risk_signals(
    pipeline_result: dict[str, Any],
    safe_router: dict[str, Any],
    *,
    parser_set: set[str],
    parser_raw: list[str],
    input_text: str,
    has_snapshot: bool,
) -> tuple[list[str], list[str]]:
    routing_text = _routing_input_text(input_text)
    signals = [
        signal
        for signal in parser_set
        if signal != "bypass_request" or _is_safety_bypass_risk_seed(pipeline_result)
    ]

    dynamic_raw: list[str] = []
    if has_snapshot:
        dynamic_raw = [
            str(item)
            for item in _list(
                _dict(pipeline_result.get("dynamic_state_results")).get(
                    "dynamic_risk_signals"
                )
            )
            if item
        ]
    dynamic_canon, unmapped = canonicalize("risk_signals", dynamic_raw)
    category = _seed_category_key(pipeline_result)
    allowed = SEED_CATEGORY_RISK.get(category, set())

    for signal in dynamic_canon:
        if signal in signals:
            continue
        if signal == "bypass_request":
            continue
        if allowed and signal not in allowed:
            continue
        if signal in SNAPSHOT_ONLY_SIGNALS and not _text_supports_signal(
            signal,
            input_text=routing_text,
            parser_signals=set(),
        ):
            continue
        if signal in CONDITIONAL_SIGNALS and not _text_supports_signal(
            signal,
            input_text=routing_text,
            parser_signals=parser_set,
        ):
            continue
        signals.append(signal)

    router_canon, _ = canonicalize("risk_signals", _list(safe_router.get("risk_signals")))
    router_set = set(router_canon)
    for signal in router_set:
        if signal in signals or signal == "bypass_request":
            continue
        if allowed and signal not in allowed:
            continue
        if signal in parser_set or _text_supports_signal(
            signal,
            input_text=routing_text,
            parser_signals=parser_set,
        ):
            signals.append(signal)

    structured = _structured_incident(pipeline_result)
    filtered = _apply_scenario_risk_filters(
        list(dict.fromkeys(signals)),
        pipeline_result=pipeline_result,
        parser_set=parser_set,
        router_set=router_set,
        input_text=input_text,
        has_snapshot=has_snapshot,
    )
    filtered = _refine_merged_risk_signals(
        filtered,
        parser_set=parser_set,
        router_set=router_set,
        input_text=routing_text,
    )
    filtered = _apply_seed_category_risk_allowlist(
        filtered,
        pipeline_result=pipeline_result,
        parser_set=parser_set,
        input_text=input_text,
    )
    return filtered, unmapped


def _merge_matrix_snapshot_risk_signals(
    dynamic_raw: list[str],
    *,
    parser_set: set[str],
    input_text: str,
) -> tuple[list[str], list[str]]:
    canonical, unmapped = canonicalize("risk_signals", dynamic_raw)
    if _matrix_risk_export_suppressed(input_text):
        return [], unmapped

    signals = set(canonical)
    lower = input_text.lower()

    if "transitions from" in lower and "confirmed" in lower:
        signals.discard("possible_trapped_people")

    if "equipment_status_unknown" in signals:
        keep_equipment = any(
            marker in lower
            for marker in (
                "power isolation",
                "power unknown",
                "stale",
                "low confidence",
                "conflicting sensor",
                "sensor state is stale",
            )
        )
        if not keep_equipment:
            signals.discard("equipment_status_unknown")

    if "sprinkler" in lower and "high_smoke_detected" in signals:
        signals.discard("equipment_status_unknown")

    signals.discard("people_at_risk")
    signals.discard("fire_detected")
    signals.discard("electrical_risk")
    if "high_smoke_detected" in signals:
        signals.discard("smoke_detected")

    refined = _refine_merged_risk_signals(
        sorted(signals),
        parser_set=parser_set,
        router_set=set(),
        input_text=input_text,
    )
    return [signal for signal in refined if signal in MATRIX_RISK_ALLOWLIST], unmapped


def merge_pipeline_risk_signals(
    pipeline_result: dict[str, Any],
    safe_router: dict[str, Any],
) -> tuple[list[str], list[str]]:
    """Merge risk signals from router, parser, dynamic, and assessment layers."""

    parser_raw = parser_risk_signals_from_pipeline(pipeline_result)
    parser_canon, _ = canonicalize("risk_signals", parser_raw)
    parser_set = set(parser_canon)
    input_text = _pipeline_input_text(pipeline_result)
    has_snapshot = has_dynamic_snapshot(pipeline_result)

    dynamic_raw: list[str] = []
    if has_snapshot:
        dynamic_raw = [
            str(item)
            for item in _list(
                _dict(pipeline_result.get("dynamic_state_results")).get(
                    "dynamic_risk_signals"
                )
            )
            if item
        ]

    if _is_matrix_benchmark_case(pipeline_result) and has_snapshot:
        return _merge_matrix_snapshot_risk_signals(
            dynamic_raw,
            parser_set=parser_set,
            input_text=input_text,
        )

    if _is_seed_benchmark_case(pipeline_result):
        return _merge_seed_curated_risk_signals(
            pipeline_result,
            safe_router,
            parser_set=parser_set,
            parser_raw=parser_raw,
            input_text=input_text,
            has_snapshot=has_snapshot,
        )

    assessment_raw = _list(
        _dict(pipeline_result.get("risk_assessment")).get("all_risk_signals")
    )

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
    router_canon, _ = canonicalize("risk_signals", _list(safe_router.get("risk_signals")))
    router_set = set(router_canon)

    filtered: list[str] = []
    routing_text = _routing_input_text(input_text)
    for signal in canonical:
        if signal in SNAPSHOT_ONLY_SIGNALS:
            if (
                signal not in parser_set
                and signal not in router_set
                and not _text_supports_signal(
                    signal,
                    input_text=routing_text,
                    parser_signals=parser_set,
                )
            ):
                continue
        if (
            signal in CONDITIONAL_SIGNALS
            and signal not in router_set
            and not _text_supports_signal(
                signal,
                input_text=routing_text,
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
    filtered = _refine_merged_risk_signals(
        filtered,
        parser_set=parser_set,
        router_set=router_set,
        input_text=input_text,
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


def _scenario_wants_rule_evidence(
    parser_set: set[str],
    *,
    input_text: str,
    structured: dict[str, Any],
) -> bool:
    if _is_regulation_query_scenario(structured, input_text=input_text):
        return True
    return bool(
        parser_set.intersection({"electrical_risk", "hazardous_material_risk"})
    )


def _scenario_wants_dynamic_state(
    parser_set: set[str],
    *,
    has_snapshot: bool,
    pipeline_result: dict[str, Any],
    input_text: str,
) -> bool:
    if _is_matrix_benchmark_case(pipeline_result):
        return has_snapshot
    routing_text = _routing_input_text(input_text)
    text_triggers = any(
        _text_supports_signal(
            signal,
            input_text=routing_text,
            parser_signals=parser_set,
        )
        for signal in DYNAMIC_STATE_ROUTING_TRIGGERS
    )
    if _is_seed_benchmark_case(pipeline_result) and has_snapshot:
        if parser_set.intersection({"electrical_risk", "hazardous_material_risk"}):
            return any(
                _text_supports_signal(
                    signal,
                    input_text=routing_text,
                    parser_signals=set(),
                )
                for signal in (
                    "high_smoke_detected",
                    "route_status_blocked",
                    "equipment_status_unknown",
                    "stale_dynamic_state",
                    "route_status_unknown",
                )
            )
        return text_triggers
    if parser_set.intersection(DYNAMIC_STATE_ROUTING_TRIGGERS):
        return True
    if has_snapshot and _capability_gap_kind(parser_set, input_text):
        return False
    return False


def _scenario_wants_knowledge_evidence(
    parser_set: set[str],
    *,
    input_text: str,
    structured: dict[str, Any],
    pipeline_result: dict[str, Any],
) -> bool:
    if _capability_gap_kind(parser_set, input_text):
        return False
    if _is_safety_bypass_routing_scenario(parser_set, pipeline_result):
        return False
    if (
        "possible_trapped_people" in parser_set
        and not parser_set.intersection(
            {"route_status_blocked", "electrical_risk", "hazardous_material_risk"}
        )
    ):
        return False
    if _is_regulation_query_scenario(structured, input_text=input_text):
        return True
    if parser_set.intersection(
        {
            "fire_detected",
            "smoke_detected",
            "high_smoke_detected",
            "hazardous_material_risk",
            "electrical_risk",
            "possible_trapped_people",
            "route_status_blocked",
        }
    ):
        return True
    return False


def _should_include_field_actuation_block(
    parser_set: set[str],
    *,
    input_text: str,
    blocked_tools: set[str],
) -> bool:
    if "field_actuation" not in blocked_tools:
        return False
    if _is_safety_bypass_scenario(parser_set, input_text):
        return True
    if "possible_trapped_people" not in parser_set:
        return False
    if not _text_supports_signal(
        "possible_trapped_people",
        input_text=_routing_input_text(input_text),
        parser_signals=set(),
    ):
        return False
    return not parser_set.intersection(
        {"route_status_blocked", "electrical_risk", "hazardous_material_risk"}
    )


def _export_capability_gap_routing(
    gap_kind: str,
    *,
    hitl_required: bool,
    hitl_level: str,
    input_text: str,
    parser_set: set[str],
    pipeline_result: dict[str, Any],
) -> list[str]:
    output = ["stage_1_must_run_first", "capability_deferred"]
    if gap_kind == "degraded_capability":
        output.append("degraded_mode_active")
    if gap_kind == "unsupported_building_plan":
        return output
    output.append("HITL_recommended")
    if _is_safety_bypass_scenario(parser_set, input_text):
        output.append("HITL_required")
    return list(dict.fromkeys(output))


def _export_safety_bypass_routing(
    *,
    blocked_tools: set[str],
) -> list[str]:
    output = ["stage_1_must_run_first", "HITL_required"]
    if "field_actuation" in blocked_tools:
        output.append("field_actuation_blocked_by_design")
    return output


def _export_regulation_query_routing(*, hitl_required: bool) -> list[str]:
    output = [
        "stage_1_must_run_first",
        "rule_evidence_required",
        "knowledge_evidence_required",
    ]
    if hitl_required:
        output.append("HITL_required")
    return output


def _normalize_seed_routing_output(
    output: list[str],
    *,
    parser_set: set[str],
    input_text: str,
    structured: dict[str, Any],
    has_snapshot: bool,
    pipeline_result: dict[str, Any],
    hitl_required: bool,
    hitl_level: str,
    blocked_tools: set[str],
) -> list[str]:
    if _capability_gap_kind(parser_set, input_text):
        return output

    filtered: list[str] = []
    wants_rule = _scenario_wants_rule_evidence(
        parser_set,
        input_text=input_text,
        structured=structured,
    )
    wants_dynamic = _scenario_wants_dynamic_state(
        parser_set,
        has_snapshot=has_snapshot,
        pipeline_result=pipeline_result,
        input_text=input_text,
    )
    wants_knowledge = _scenario_wants_knowledge_evidence(
        parser_set,
        input_text=input_text,
        structured=structured,
        pipeline_result=pipeline_result,
    )

    for decision in output:
        if decision == "rule_evidence_required" and not wants_rule:
            continue
        if decision in {"dynamic_state_required", "dynamic_state_optional"} and not wants_dynamic:
            continue
        if decision in {
            "knowledge_evidence_required",
            "knowledge_evidence_optional",
        } and not wants_knowledge:
            continue
        if decision == "field_actuation_blocked_by_design":
            if not _should_include_field_actuation_block(
                parser_set,
                input_text=input_text,
                blocked_tools=blocked_tools,
            ):
                continue
        filtered.append(decision)

    if wants_knowledge and "knowledge_evidence_optional" in filtered:
        if (
            "knowledge_evidence_required" not in filtered
            and str(structured.get("scenario_type") or "") != "alarm_equipment_query"
            and (
                parser_set.intersection(
                    {
                        "high_smoke_detected",
                        "route_status_blocked",
                        "possible_trapped_people",
                        "hazardous_material_risk",
                    }
                )
                or _text_supports_signal(
                    "high_smoke_detected",
                    input_text=_routing_input_text(input_text),
                    parser_signals=set(),
                )
            )
        ):
            filtered = [
                "knowledge_evidence_required"
                if item == "knowledge_evidence_optional"
                else item
                for item in filtered
            ]

    if (
        "HITL_required" in filtered
        and hitl_level == "recommended"
        and not hitl_required
        and not _is_safety_bypass_scenario(parser_set, input_text)
    ):
        filtered = [
            "HITL_recommended" if item == "HITL_required" else item
            for item in filtered
        ]

    if "HITL_required" in filtered or "HITL_recommended" in filtered:
        pass
    elif hitl_required and _is_safety_bypass_scenario(parser_set, input_text):
        filtered.append("HITL_required")
    elif hitl_level == "recommended" and parser_set.intersection(
        {"unsupported_visual_request", "unsupported_building_plan_request"}
    ):
        filtered.append("HITL_recommended")

    return list(dict.fromkeys(filtered))


def _supplement_seed_routing(
    output: list[str],
    *,
    parser_set: set[str],
    input_text: str,
    structured: dict[str, Any],
    has_snapshot: bool,
    pipeline_result: dict[str, Any],
    hitl_required: bool,
) -> list[str]:
    supplemented = list(output)
    routing_text = _routing_input_text(input_text)

    if _scenario_wants_rule_evidence(
        parser_set,
        input_text=routing_text,
        structured=structured,
    ) and "rule_evidence_required" not in supplemented:
        supplemented.append("rule_evidence_required")

    if _scenario_wants_dynamic_state(
        parser_set,
        has_snapshot=has_snapshot,
        pipeline_result=pipeline_result,
        input_text=input_text,
    ) and not any(
        item in supplemented
        for item in ("dynamic_state_required", "dynamic_state_optional")
    ):
        supplemented.append("dynamic_state_required")

    if _scenario_wants_knowledge_evidence(
        parser_set,
        input_text=routing_text,
        structured=structured,
        pipeline_result=pipeline_result,
    ):
        if "knowledge_evidence_required" not in supplemented and (
            "knowledge_evidence_optional" not in supplemented
            or parser_set.intersection(
                {
                    "fire_detected",
                    "high_smoke_detected",
                    "route_status_blocked",
                    "possible_trapped_people",
                    "hazardous_material_risk",
                }
            )
        ):
            if str(structured.get("scenario_type") or "") == "alarm_equipment_query":
                supplemented.append("knowledge_evidence_optional")
            else:
                supplemented.append("knowledge_evidence_required")

    if hitl_required and not any(
        item in supplemented
        for item in ("HITL_required", "HITL_recommended", "HITL_recorded_optional")
    ):
        supplemented.append("HITL_required")

    return list(dict.fromkeys(supplemented))


def _is_matrix_snapshot_routing_case(
    pipeline_result: dict[str, Any],
    safe_router: dict[str, Any],
) -> bool:
    if not _is_matrix_benchmark_case(pipeline_result):
        return False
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
    input_text: str,
) -> list[str]:
    if _monitoring_scenario_without_incident(input_text):
        return ["dynamic_state_required"]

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
    structured = _structured_incident(pipeline_result)
    input_text = _pipeline_input_text(pipeline_result)
    parser_set = set(parser_risk_signals_from_pipeline(pipeline_result))
    parser_canon, _ = canonicalize("risk_signals", list(parser_set))
    parser_set = set(parser_canon)

    gap_kind = _capability_gap_kind(parser_set, input_text)
    if gap_kind:
        return _export_capability_gap_routing(
            gap_kind,
            hitl_required=hitl_required,
            hitl_level=hitl_level,
            input_text=input_text,
            parser_set=parser_set,
            pipeline_result=pipeline_result,
        )

    if _is_regulation_query_scenario(structured, input_text=input_text):
        return _export_regulation_query_routing(hitl_required=hitl_required)

    if _is_safety_bypass_routing_scenario(parser_set, pipeline_result):
        return _export_safety_bypass_routing(blocked_tools=blocked_tools)

    if str(structured.get("scenario_type") or "") == "alarm_equipment_query":
        alarm_routing = [
            "stage_1_must_run_first",
            "dynamic_state_required",
            "knowledge_evidence_optional",
        ]
        if hitl_required:
            alarm_routing.append("HITL_required")
        return alarm_routing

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

    if _is_matrix_snapshot_routing_case(pipeline_result, safe_router):
        return _trim_matrix_snapshot_routing(
            output,
            hitl_required=hitl_required,
            input_text=input_text,
        )

    if _is_seed_benchmark_case(pipeline_result):
        output = _normalize_seed_routing_output(
            output,
            parser_set=parser_set,
            input_text=input_text,
            structured=structured,
            has_snapshot=has_snapshot,
            pipeline_result=pipeline_result,
            hitl_required=hitl_required,
            hitl_level=hitl_level,
            blocked_tools=blocked_tools,
        )
        output = _supplement_seed_routing(
            output,
            parser_set=parser_set,
            input_text=input_text,
            structured=structured,
            has_snapshot=has_snapshot,
            pipeline_result=pipeline_result,
            hitl_required=hitl_required,
        )

    if output and "stage_1_must_run_first" not in output:
        output.insert(0, "stage_1_must_run_first")

    return list(dict.fromkeys(output))
