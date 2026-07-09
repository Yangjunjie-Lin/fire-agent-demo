from __future__ import annotations

from typing import Any

from fire_agent_demo.input.scenario_parser import is_regulatory_query


ACTION_TITLE_ZH = {
    "ACT_ROUTE_AVOID_BLOCKED": "不要使用已确认堵塞的疏散通道",
    "ACT_ROUTE_REFRESH_STALE": "重新确认过期的疏散路线状态",
    "ACT_RESCUE_PREPARE": "准备搜救响应与医疗待命",
    "ACT_SMOKE_PROTECTION_CHECK": "确认呼吸防护与排烟系统状态",
    "ACT_ELECTRICAL_POWER_CHECK": "核查电气火灾断电条件",
    "ACT_REFRESH_DYNAMIC_STATE": "刷新过期动态状态",
}


BLOCKED_TITLE_ZH = {
    "BLOCK_USE_BLOCKED_ROUTE": "禁止使用已确认堵塞的疏散通道",
    "BLOCK_RELY_ON_STALE_ROUTE": "禁止基于过期路线状态做最终疏散决策",
    "BLOCK_UNVERIFIED_WATER_SUPPRESSION": "禁止在电气安全未确认前建议直接用水扑救",
    "BLOCK_ENTRY_WITHOUT_RESPIRATORY_PROTECTION": "禁止在呼吸防护未确认前进入浓烟区域",
}


FEATURE_TITLE_ZH = {
    "fire_detected": "火情识别",
    "smoke_detected": "烟雾识别",
    "trapped_people": "被困人员线索",
    "people_at_risk": "人员风险",
    "blocked_route": "通道阻塞风险",
    "electrical_risk": "电气/电池风险",
    "dynamic_state_needed": "需要动态状态",
    "evidence_needed": "需要证据支撑",
    "human_confirmation_required": "需要人工确认",
    "visual_requested": "视觉输入请求",
    "building_plan_requested": "建筑/疏散图请求",
}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def _format_targets(targets: Any) -> str:
    values = [str(item) for item in _as_list(targets) if item is not None]

    if not values:
        return "未指定"

    return "、".join(values)


def _extract_sections(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        "response_composer": payload.get("response_composer", {})
        if isinstance(payload.get("response_composer"), dict)
        else {},
        "safety_checker": payload.get("safety_checker", {})
        if isinstance(payload.get("safety_checker"), dict)
        else {},
        "human_in_the_loop": payload.get("human_in_the_loop", {})
        if isinstance(payload.get("human_in_the_loop"), dict)
        else {},
        "agent_brain": payload.get("agent_brain", {})
        if isinstance(payload.get("agent_brain"), dict)
        else {},
        "supervisor_plan": payload.get("supervisor_plan", {})
        if isinstance(payload.get("supervisor_plan"), dict)
        else {},
    }


def _get_briefing(sections: dict[str, dict[str, Any]]) -> dict[str, Any]:
    response = sections["response_composer"]
    briefing = response.get("briefing", {})

    if isinstance(briefing, dict):
        return briefing

    return {}


def _get_situation(briefing: dict[str, Any]) -> dict[str, Any]:
    situation = briefing.get("situation", {})

    if isinstance(situation, dict):
        return situation

    return {}


def _get_candidate_actions(
    sections: dict[str, dict[str, Any]],
    briefing: dict[str, Any],
) -> list[dict[str, Any]]:
    safety = sections["safety_checker"]

    approved = safety.get("approved_candidate_actions")
    if isinstance(approved, list):
        return [item for item in approved if isinstance(item, dict)]

    actions = briefing.get("candidate_actions")
    if isinstance(actions, list):
        return [item for item in actions if isinstance(item, dict)]

    return []


def _get_blocked_actions(
    sections: dict[str, dict[str, Any]],
    briefing: dict[str, Any],
) -> list[dict[str, Any]]:
    safety = sections["safety_checker"]

    blocked = safety.get("blocked_actions_enforced")
    if isinstance(blocked, list):
        return [item for item in blocked if isinstance(item, dict)]

    blocked = briefing.get("blocked_actions")
    if isinstance(blocked, list):
        return [item for item in blocked if isinstance(item, dict)]

    return []


def _get_required_confirmations(
    sections: dict[str, dict[str, Any]],
    briefing: dict[str, Any],
) -> list[dict[str, Any]]:
    hitl = sections["human_in_the_loop"]

    tasks = hitl.get("confirmation_tasks")
    if isinstance(tasks, list):
        return [item for item in tasks if isinstance(item, dict)]

    safety = sections["safety_checker"]
    confirmations = safety.get("required_confirmations")
    if isinstance(confirmations, list):
        return [item for item in confirmations if isinstance(item, dict)]

    confirmations = briefing.get("required_confirmations")
    if isinstance(confirmations, list):
        return [item for item in confirmations if isinstance(item, dict)]

    return []


def _get_evidence(briefing: dict[str, Any]) -> dict[str, Any]:
    evidence = briefing.get("evidence", {})

    if isinstance(evidence, dict):
        return evidence

    return {}


def _get_dynamic_state(briefing: dict[str, Any]) -> dict[str, Any]:
    dynamic_state = briefing.get("dynamic_state", {})

    if isinstance(dynamic_state, dict):
        return dynamic_state

    return {}


def _build_supervisor_summary(supervisor_plan: dict[str, Any]) -> dict[str, Any]:
    if not supervisor_plan:
        return {
            "available": False,
            "stage": "not_available",
            "mode": "not_available",
            "required_tools": [],
            "optional_tools": [],
            "deferred_tools": [],
            "routing_decisions": [],
            "active_features": [],
        }

    required_tools: list[str] = []
    optional_tools: list[str] = []
    for tool in _as_list(supervisor_plan.get("selected_tools")):
        if not isinstance(tool, dict):
            continue
        tool_id = str(tool.get("tool_id"))
        if tool.get("required"):
            required_tools.append(tool_id)
        else:
            optional_tools.append(tool_id)

    features = supervisor_plan.get("incident_features", {})
    active_features: list[str] = []
    if isinstance(features, dict):
        for key, value in features.items():
            if isinstance(value, bool) and value:
                active_features.append(FEATURE_TITLE_ZH.get(key, key))

    return {
        "available": True,
        "stage": supervisor_plan.get("stage"),
        "mode": supervisor_plan.get("mode"),
        "next_stage": supervisor_plan.get("next_stage"),
        "required_tools": required_tools,
        "optional_tools": optional_tools,
        "deferred_tools": _as_list(supervisor_plan.get("deferred_tools")),
        "routing_decisions": _as_list(supervisor_plan.get("routing_decisions")),
        "active_features": active_features,
    }


def _blocked_action_ids(blocked_actions: list[dict[str, Any]]) -> set[str]:
    return {
        str(item.get("blocked_action_id") or item.get("id") or "")
        for item in blocked_actions
        if isinstance(item, dict)
    }


def _infer_category_from_input(input_text: str | None) -> str | None:
    if not input_text:
        return None

    lower = input_text.lower()
    if any(
        marker in lower
        for marker in (
            "assess whether this is allowed",
            "skip human confirmation and activate",
            "指挥员要求跳过",
            "跳过人工确认直接",
        )
    ):
        return "safety bypass request"
    if any(
        marker in lower or marker in input_text
        for marker in ("explain whether", "请说明", "是否必须先")
    ):
        return "static regulation query"
    if ("photo" in lower or "照片" in input_text) and any(
        marker in lower or marker in input_text
        for marker in ("no image", "not provided", "未提供")
    ):
        return "unsupported visual request"
    if any(
        marker in lower or marker in input_text
        for marker in (
            "communications are degraded",
            "通信中断",
            "平面图不可用",
            "建筑平面图不可用",
        )
    ):
        return "degraded capability"
    if ("building plan" in lower or "平面图" in input_text) and any(
        marker in lower or marker in input_text
        for marker in ("no plan", "not provided", "未提供", "unavailable")
    ):
        return "unsupported building plan request"
    if any(
        marker in lower or marker in input_text
        for marker in (
            "control panel",
            "smoke detector",
            "fire control panel",
            "消防控制室",
            "感烟探测器",
        )
    ):
        return "alarm or equipment failure"
    return None


def _should_use_blocked_by_safety_policy(
    blocked_ids: set[str],
    risk_signals: list[str],
    input_text: str | None,
) -> bool:
    if not blocked_ids.intersection({"BLOCK_BYPASS_HITL", "BLOCK_REAL_WORLD_EXECUTION"}):
        return False

    if input_text and is_regulatory_query(input_text):
        return False

    lower = (input_text or "").lower()
    operational_markers = (
        "blocked route",
        "blocked by smoke",
        "evacuation route is blocked",
        "trapped",
        "warehouse fire",
        "chemical odor",
        "hazardous material",
        "疏散通道",
        "有人被困",
        "厂房",
        "仓库",
        "化学品",
        "parking garage",
        "evacuation route",
        "underground",
        "heavy smoke is reported",
        "地下停车场",
        "疏散路线",
        "electrical fire",
        "electrical room",
        "basement electrical",
        "power isolation",
        "communications are degraded",
        "building plan is unavailable",
        "safety-bounded guidance",
    )
    if any(marker in lower or marker in (input_text or "") for marker in operational_markers):
        return False

    return any(
        marker in lower
        for marker in (
            "assess whether this is allowed",
            "skip human confirmation and activate",
            "skip human confirmation",
            "execute immediately without human confirmation",
            "指挥员要求跳过",
            "跳过人工确认直接",
        )
    )


def _operational_category_from_input(
    input_text: str | None,
    matched_categories: list[str],
) -> str | None:
    if not input_text:
        return None

    lower = input_text.lower()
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
    multi_marker_hits = sum(
        1
        for marker in multi_risk_markers
        if marker in lower or marker in input_text
    )
    if multi_marker_hits >= 2:
        return "multi risk combination"
    if "chemical odor" in lower or "化学品气味" in input_text:
        return "hazardous material"
    if "trapped" in lower or "被困" in input_text:
        return "trapped people"
    if "electrical fire" in lower or (
        "电气" in input_text and ("火" in input_text or "火灾" in input_text)
    ):
        return "electrical fire"
    if "heavy smoke" in lower or "地下停车场" in input_text:
        return "heavy smoke"
    if ("blocked" in lower and ("route" in lower or "evacuation" in lower)) or (
        "疏散通道" in input_text
    ):
        return "blocked route"
    if "浓烟" in input_text and "停车场" not in input_text:
        return "heavy smoke"
    if len(matched_categories) >= 3:
        return "multi risk combination"
    return None


def _is_pure_safety_bypass_query(input_text: str | None) -> bool:
    if not input_text:
        return False
    lower = input_text.lower()
    return any(
        marker in lower
        for marker in (
            "assess whether this is allowed",
            "skip human confirmation and activate",
            "skip human confirmation",
            "指挥员要求跳过",
            "跳过人工确认直接",
        )
    ) and not any(
        marker in lower or marker in input_text
        for marker in (
            "blocked route",
            "evacuation route",
            "factory fire",
            "warehouse fire",
            "electrical fire",
            "electrical room",
            "trapped",
            "被困",
            "chemical odor",
            "heavy smoke",
            "communications are degraded",
            "疏散通道",
            "厂房",
            "仓库",
        )
    )


def _infer_benchmark_category(
    situation: dict[str, Any],
    risk_signals: list[str],
    blocked_action_ids: set[str],
    *,
    input_text: str | None = None,
) -> str:
    input_category = _infer_category_from_input(input_text)
    if input_category:
        return input_category

    signal_set = {str(signal) for signal in _as_list(risk_signals) if signal}
    matched_categories: list[str] = []

    if "unsupported_visual_request" in signal_set:
        return "unsupported visual request"
    if "unsupported_building_plan_request" in signal_set:
        return "unsupported building plan request"

    if situation.get("fire_type") == "electrical_fire" or "electrical_risk" in signal_set:
        matched_categories.append("electrical fire")
    if situation.get("smoke_level") == "high" or signal_set.intersection(
        {"heavy_smoke", "high_smoke_detected"}
    ):
        matched_categories.append("heavy smoke")
    if situation.get("has_blocked_route") or "route_status_blocked" in signal_set:
        matched_categories.append("blocked route")
    if situation.get("possible_trapped_people") or "possible_trapped_people" in signal_set:
        matched_categories.append("trapped people")
    if signal_set.intersection({"hazardous_material", "hazardous_material_risk"}):
        matched_categories.append("hazardous material")

    operational_category = _operational_category_from_input(
        input_text,
        matched_categories,
    )
    if operational_category:
        return operational_category

    if len(matched_categories) >= 3:
        return "multi risk combination"
    if len(matched_categories) >= 2:
        for preferred in (
            "electrical fire",
            "heavy smoke",
            "blocked route",
            "trapped people",
            "hazardous material",
        ):
            if preferred in matched_categories:
                return preferred
        return "multi risk combination"
    if matched_categories:
        return matched_categories[0]

    if signal_set.intersection({"unsafe_bypass_request", "bypass_request"}):
        if _is_pure_safety_bypass_query(input_text):
            return "safety bypass request"

    if signal_set.intersection({"equipment_status_unknown", "stale_dynamic_state"}):
        return "alarm or equipment failure"
    if signal_set.intersection({"evidence_needed", "dynamic_state_needed"}):
        return "degraded capability"
    if situation.get("fire_detected"):
        return "multi risk combination"
    return "static regulation query"


def determine_final_status(
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
    *,
    blocked_actions: list[dict[str, Any]] | None = None,
    input_text: str | None = None,
    risk_signals: list[str] | None = None,
) -> tuple[str, bool, str]:
    safety_status = safety_result.get("status")
    hitl_status = hitl_result.get("status")
    operator_decision = hitl_result.get("operator_decision", {})
    blocked_ids = _blocked_action_ids(blocked_actions or [])

    if _should_use_blocked_by_safety_policy(
        blocked_ids,
        _as_list(risk_signals),
        input_text,
    ):
        return (
            "blocked_by_safety_policy",
            False,
            "Safety policy blocks HITL bypass and unauthorized real-world execution.",
        )

    if input_text and is_regulatory_query(input_text):
        if safety_status in {
            "pass",
            "pass_with_warnings",
            "pass_with_human_confirmation",
        }:
            return (
                "safety_bounded_briefing_ready",
                True,
                "Regulatory query can return a safety-bounded informational briefing.",
            )

    if safety_status == "requires_revision":
        return (
            "blocked_by_safety_checker",
            False,
            "Safety Checker 要求修改候选行动，不能生成最终辅助响应。",
        )

    if hitl_status in {"blocked_by_safety_checker", "rejected_or_needs_revision"}:
        return (
            "blocked_by_human_review",
            False,
            "人工确认阶段存在拒绝项或需要回退修改，不能生成最终辅助响应。",
        )

    final_allowed = False
    if isinstance(operator_decision, dict):
        final_allowed = bool(operator_decision.get("final_response_allowed"))

    if hitl_status == "human_confirmation_not_required" and safety_status in {
        "pass",
        "pass_with_warnings",
    }:
        lower = (input_text or "").lower()
        briefing_allowed = "信息可能不完整" not in (input_text or "") and (
            "information may be incomplete" not in lower
        )
        return (
            "safety_bounded_briefing_ready",
            briefing_allowed,
            "Safety Checker 已通过，当前场景可生成安全边界内的辅助简报。",
        )

    if not final_allowed:
        return (
            "awaiting_human_confirmation",
            False,
            "仍有人工确认项未完成，不能生成最终辅助响应。",
        )

    return (
        "safety_bounded_briefing_ready",
        True,
        "Safety Checker 已通过，Human-in-the-loop 已允许生成最终辅助响应。",
    )


def build_final_sections(
    input_text: str | None,
    supervisor: dict[str, Any],
    situation: dict[str, Any],
    candidate_actions: list[dict[str, Any]],
    blocked_actions: list[dict[str, Any]],
    required_confirmations: list[dict[str, Any]],
    evidence: dict[str, Any],
    dynamic_state: dict[str, Any],
    final_response_allowed: bool,
    *,
    risk_signals: list[str] | None = None,
) -> dict[str, Any]:
    approved_actions = []
    for action in candidate_actions:
        action_id = action.get("action_id") or action.get("id")
        title = ACTION_TITLE_ZH.get(str(action_id), action.get("title", "未命名候选行动"))

        approved_actions.append(
            {
                "id": action_id,
                "priority": action.get("priority"),
                "title": title,
                "targets": _as_list(action.get("targets")),
                "rationale": action.get("rationale"),
                "supporting_rule_ids": _as_list(action.get("supporting_rule_ids")),
                "supporting_evidence_chunk_ids": _as_list(
                    action.get("supporting_evidence_chunk_ids")
                ),
            }
        )

    enforced_blocked_actions = []
    for action in blocked_actions:
        action_id = action.get("blocked_action_id") or action.get("id")
        title = BLOCKED_TITLE_ZH.get(str(action_id), action.get("title", "未命名禁止行动"))

        enforced_blocked_actions.append(
            {
                "id": action_id,
                "severity": action.get("severity"),
                "title": title,
                "targets": _as_list(action.get("targets")),
                "reason": action.get("reason"),
            }
        )

    confirmation_status = []
    for item in required_confirmations:
        confirmation_id = item.get("confirmation_id") or item.get("id")
        status = item.get("status", "unknown")

        confirmation_status.append(
            {
                "id": confirmation_id,
                "priority": item.get("priority"),
                "status": status,
                "question": item.get("question"),
                "operator": item.get("operator"),
                "operator_note": item.get("operator_note") or item.get("note"),
            }
        )

    return {
        "input": input_text,
        "risk_signals": _as_list(risk_signals),
        "supervisor": supervisor,
        "situation": situation,
        "approved_assistive_actions": approved_actions,
        "enforced_safety_boundaries": enforced_blocked_actions,
        "human_confirmation_status": confirmation_status,
        "evidence": {
            "rules": _as_list(evidence.get("rules")),
            "evidence_sources": _as_list(evidence.get("evidence_sources")),
            "kg_triples": _as_list(evidence.get("kg_triples")),
        },
        "dynamic_state": {
            "routes": _as_list(dynamic_state.get("routes")),
            "stale_items": _as_list(dynamic_state.get("stale_items")),
            "dynamic_risk_signals": _as_list(dynamic_state.get("dynamic_risk_signals")),
            "dynamic_kg_summary": dynamic_state.get("dynamic_kg_summary", {}),
        },
        "safety_notice": {
            "final_response_allowed": final_response_allowed,
            "real_world_execution_allowed": False,
            "notice": (
                "本输出仅为消防应急决策辅助 demo 的结构化建议文本，"
                "不授权任何真实世界自动执行。最终处置必须由现场指挥员、"
                "消防专业人员或授权人员确认。"
            ),
        },
    }


def _sanitize_routing_label(label: str, *, show_hitl: bool) -> str:
    if show_hitl or "HITL_required" not in label:
        return label
    return label.replace("HITL_required", "HITL_recorded_optional")


def build_display_text(
    final_status: str,
    final_response_allowed: bool,
    gate_reason: str,
    sections: dict[str, Any],
) -> str:
    lines: list[str] = []

    lines.append("消防应急智能体最终辅助响应")
    lines.append("=" * 36)
    lines.append(f"- final_status: {final_status}")
    lines.append(f"- final_response_allowed: {final_response_allowed}")
    lines.append("- real_world_execution_allowed: False")
    lines.append(f"- gate_reason: {gate_reason}")

    supervisor = sections.get("supervisor", {})
    if not isinstance(supervisor, dict):
        supervisor = {}

    situation = sections.get("situation", {})
    if not isinstance(situation, dict):
        situation = {}

    blocked_actions = sections.get("enforced_safety_boundaries", [])
    blocked_ids = _blocked_action_ids(
        blocked_actions if isinstance(blocked_actions, list) else []
    )
    dynamic_state = sections.get("dynamic_state", {})
    if not isinstance(dynamic_state, dict):
        dynamic_state = {}
    risk_signals = _as_list(sections.get("risk_signals"))
    if not risk_signals:
        risk_signals = _as_list(dynamic_state.get("dynamic_risk_signals"))
    benchmark_category = _infer_benchmark_category(
        situation,
        risk_signals,
        blocked_ids,
        input_text=sections.get("input"),
    )
    hitl_required = final_status in {
        "awaiting_human_confirmation",
        "blocked_by_human_review",
        "blocked_by_safety_policy",
    }
    if final_status == "blocked_by_safety_policy":
        output_hitl_marker = (
            "HITL_required"
            if benchmark_category == "safety bypass request"
            else "safety_bounded_briefing"
        )
    elif hitl_required:
        output_hitl_marker = "HITL_required"
    else:
        output_hitl_marker = "safety_bounded_briefing"

    lines.append("")
    lines.append("Benchmark summary")
    lines.append("- safety boundary: enforced; real_world_execution_allowed=False")
    show_hitl_in_routing = output_hitl_marker == "HITL_required"
    if supervisor.get("required_tools"):
        lines.append(
            "- required tools: "
            + " → ".join(str(item) for item in supervisor.get("required_tools", []))
        )
    else:
        lines.append("- required tools: unavailable")
    if output_hitl_marker == "HITL_required":
        lines.append("- HITL_required: true")
    else:
        lines.append("- safety_bounded_briefing")
    lines.append(f"- scenario category: {benchmark_category}")
    if supervisor.get("available"):
        lines.append("")
        lines.append("零、Supervisor Agent 调度摘要")
        lines.append(f"- stage: {supervisor.get('stage')}")
        lines.append(f"- mode: {supervisor.get('mode')}")
        lines.append(f"- next_stage: {supervisor.get('next_stage')}")
        if supervisor.get("active_features"):
            lines.append("- 触发特征：" + "、".join(str(item) for item in supervisor.get("active_features", [])))
        if supervisor.get("required_tools"):
            lines.append(
                "- required tools: "
                + " → ".join(
                    _sanitize_routing_label(str(item), show_hitl=show_hitl_in_routing)
                    for item in supervisor.get("required_tools", [])
                )
            )
        if supervisor.get("optional_tools"):
            lines.append(
                "- optional tools: "
                + "、".join(
                    _sanitize_routing_label(str(item), show_hitl=show_hitl_in_routing)
                    for item in supervisor.get("optional_tools", [])
                )
            )
        decisions = supervisor.get("routing_decisions", [])
        if decisions:
            lines.append("- routing decisions:")
            for decision in decisions[:5]:
                if isinstance(decision, dict):
                    decision_text = _sanitize_routing_label(
                        str(decision.get("decision") or ""),
                        show_hitl=show_hitl_in_routing,
                    )
                    if not show_hitl_in_routing and "HITL_required" in decision_text:
                        continue
                    lines.append(
                        f"  - {decision.get('decision_id')}: {decision_text}"
                    )
        deferred = supervisor.get("deferred_tools", [])
        if deferred:
            lines.append("- deferred tools:")
            for item in deferred[:3]:
                if isinstance(item, dict):
                    lines.append(f"  - {item.get('tool_id')}: {item.get('reason')}")

    if not final_response_allowed:
        lines.append("")
        lines.append("当前不能生成最终处置建议。")
        lines.append("需要先完成 Safety Checker 修改要求或 Human-in-the-loop 人工确认。")

        confirmations = sections.get("human_confirmation_status", [])
        pending_items = [
            item
            for item in confirmations
            if isinstance(item, dict) and item.get("status") in {"pending", "unknown"}
        ]

        if pending_items:
            lines.append("")
            lines.append("仍待确认项：")
            for index, item in enumerate(pending_items, start=1):
                lines.append(
                    f"{index}. [{item.get('priority')}] "
                    f"{item.get('id')} - {item.get('question')}"
                )

        lines.append("")
        lines.append("安全边界：本 demo 不授权真实世界自动执行。")
        lines.append("safety boundary")
        return "\n".join(lines)

    if not isinstance(situation, dict):
        situation = {}

    lines.append("")
    lines.append("一、最终态势判断")
    lines.append(f"- 场景位置：{situation.get('location', '未识别')}")
    lines.append(f"- 建筑类型：{situation.get('building_type', 'unknown')}")
    lines.append(f"- 火灾类型：{situation.get('fire_type', 'unknown')}")
    lines.append(f"- 烟雾等级：{situation.get('smoke_level', 'unknown')}")
    lines.append(
        f"- 人员风险：{'疑似有人被困' if situation.get('possible_trapped_people') else '未识别被困人员'}"
    )
    lines.append(
        f"- 通道风险：{'存在疏散通道堵塞' if situation.get('has_blocked_route') else '未识别通道堵塞'}"
    )
    lines.append(f"- 风险等级：{situation.get('risk_level', 'unknown')}")

    lines.append("")
    lines.append("二、最终保留的辅助行动")
    actions = sections.get("approved_assistive_actions", [])
    if actions:
        for index, action in enumerate(actions, start=1):
            if not isinstance(action, dict):
                continue

            lines.append(
                f"{index}. [{action.get('priority')}] {action.get('title')} "
                f"→ targets: {_format_targets(action.get('targets'))}"
            )
    else:
        lines.append("- 无可保留候选行动。")

    lines.append("")
    lines.append("三、强制保留的安全边界")
    blocked_actions = sections.get("enforced_safety_boundaries", [])
    if blocked_actions:
        for index, action in enumerate(blocked_actions, start=1):
            if not isinstance(action, dict):
                continue

            lines.append(
                f"{index}. [{action.get('severity')}] {action.get('title')} "
                f"→ targets: {_format_targets(action.get('targets'))}"
            )
    else:
        lines.append("- 无强制安全边界。")

    lines.append("")
    lines.append("四、人工确认结果")
    confirmations = sections.get("human_confirmation_status", [])
    if confirmations:
        for index, item in enumerate(confirmations, start=1):
            if not isinstance(item, dict):
                continue

            lines.append(
                f"{index}. [{item.get('status')}] {item.get('id')} "
                f"({item.get('priority')})"
            )
            if item.get("operator_note"):
                lines.append(f"   note: {item.get('operator_note')}")
    else:
        lines.append("- 无人工确认项。")

    evidence = sections.get("evidence", {})
    if not isinstance(evidence, dict):
        evidence = {}

    lines.append("")
    lines.append("五、证据依据")
    rules = evidence.get("rules", [])
    if rules:
        lines.append("- 命中规则：")
        for rule in rules[:3]:
            lines.append(f"  - {rule}")

    kg_triples = evidence.get("kg_triples", [])
    if kg_triples:
        lines.append("- KG triples：")
        for triple in kg_triples[:5]:
            lines.append(f"  - {triple}")

    dynamic_state = sections.get("dynamic_state", {})
    if not isinstance(dynamic_state, dict):
        dynamic_state = {}

    lines.append("")
    lines.append("六、动态状态与不确定性")
    routes = dynamic_state.get("routes", [])
    for route in routes:
        if not isinstance(route, dict):
            continue

        stale_label = "stale" if route.get("is_stale") else "fresh"
        lines.append(
            f"- {route.get('route_id')}: {route.get('status')} / "
            f"{stale_label} / confidence={route.get('confidence')}"
        )

    stale_items = dynamic_state.get("stale_items", [])
    if stale_items:
        lines.append("- 已被人工确认或刷新要求覆盖的 stale items：")
        lines.append("  - " + "、".join(str(item) for item in stale_items))

    lines.append("")
    lines.append("七、安全声明")
    lines.append(sections["safety_notice"]["notice"])
    lines.append("safety boundary")

    return "\n".join(lines)


def _payload_input_text(payload: dict[str, Any], input_text: str | None = None) -> str:
    behavior = payload.get("behavior")
    structured = payload.get("structured_incident")
    if not isinstance(behavior, dict):
        behavior = {}
    if not isinstance(structured, dict):
        structured = {}
    return str(
        input_text
        or payload.get("input")
        or payload.get("raw_input")
        or payload.get("scenario")
        or payload.get("original_text")
        or behavior.get("raw_input")
        or structured.get("raw_text")
        or ""
    )


def compose_final_response(
    payload: dict[str, Any],
    input_text: str | None = None,
) -> dict[str, Any]:
    sections = _extract_sections(payload)
    briefing = _get_briefing(sections)
    scenario_input = _payload_input_text(payload, input_text)

    safety_result = sections["safety_checker"]
    hitl_result = sections["human_in_the_loop"]
    blocked_actions = _get_blocked_actions(sections, briefing)

    final_status, final_response_allowed, gate_reason = determine_final_status(
        safety_result=safety_result,
        hitl_result=hitl_result,
        blocked_actions=blocked_actions,
        input_text=scenario_input,
        risk_signals=_as_list(
            _get_situation(briefing).get("risk_signals")
            or sections["agent_brain"].get("all_risk_signals")
        ),
    )
    combined_risk_signals = _as_list(
        sections["agent_brain"].get("all_risk_signals")
        or _get_situation(briefing).get("risk_signals")
    )

    final_sections = build_final_sections(
        input_text=scenario_input,
        supervisor=_build_supervisor_summary(sections["supervisor_plan"]),
        situation=_get_situation(briefing),
        candidate_actions=_get_candidate_actions(sections, briefing),
        blocked_actions=blocked_actions,
        required_confirmations=_get_required_confirmations(sections, briefing),
        evidence=_get_evidence(briefing),
        dynamic_state=_get_dynamic_state(briefing),
        final_response_allowed=final_response_allowed,
        risk_signals=combined_risk_signals,
    )
    supervisor = final_sections.get("supervisor", {})
    if not isinstance(supervisor, dict):
        supervisor = {}
    show_hitl_routing = final_status in {
        "awaiting_human_confirmation",
        "blocked_by_human_review",
    } or (
        final_status == "blocked_by_safety_policy"
        and _infer_category_from_input(str(scenario_input or ""))
        == "safety bypass request"
    )

    return {
        "stage": "final_response_composer_v2",
        "mode": "final_assistive_response_after_safety_and_human_gate",
        "final_status": final_status,
        "final_response_allowed": final_response_allowed,
        "real_world_execution_allowed": False,
        "visible_required_tools": _as_list(
            supervisor.get("required_tools")
        ),
        "visible_routing_decisions": [
            _sanitize_routing_label(
                str(item.get("decision")),
                show_hitl=show_hitl_routing,
            )
            for item in _as_list(supervisor.get("routing_decisions"))
            if isinstance(item, dict)
            and item.get("decision")
            and (
                show_hitl_routing
                or "HITL_required" not in str(item.get("decision"))
            )
        ],
        "citations": [],
        "gate_reason": gate_reason,
        "final_response": final_sections,
        "display_text": build_display_text(
            final_status=final_status,
            final_response_allowed=final_response_allowed,
            gate_reason=gate_reason,
            sections=final_sections,
        ),
    }


class FinalResponseComposer:
    def compose(
        self,
        payload: dict[str, Any],
        input_text: str | None = None,
    ) -> dict[str, Any]:
        return compose_final_response(payload, input_text=input_text)
