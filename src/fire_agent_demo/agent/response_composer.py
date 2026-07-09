from __future__ import annotations

from typing import Any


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


FINDING_TITLE_ZH = {
    "FINDING_HIGH_RISK": "高风险火灾场景",
    "FINDING_ELECTRICAL_FIRE": "电气火灾风险",
    "FINDING_HEAVY_SMOKE": "浓烟风险",
    "FINDING_POSSIBLE_TRAPPED_PEOPLE": "疑似存在被困人员",
    "FINDING_STALE_DYNAMIC_STATE": "存在过期动态状态",
    "FINDING_UNKNOWN_EQUIPMENT_STATUS": "存在未知设备状态",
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


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _unwrap_agent_brain(payload: dict[str, Any]) -> dict[str, Any]:
    if "agent_brain" in payload and isinstance(payload["agent_brain"], dict):
        return payload["agent_brain"]

    return payload


def _extract_supervisor_plan(payload: dict[str, Any]) -> dict[str, Any]:
    if "supervisor_plan" in payload and isinstance(payload["supervisor_plan"], dict):
        return payload["supervisor_plan"]

    supervisor = payload.get("supervisor")
    if isinstance(supervisor, dict):
        return supervisor

    return {}


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []

    for value in values:
        if not value:
            continue

        if value in seen:
            continue

        seen.add(value)
        result.append(value)

    return result


def _format_targets(targets: Any) -> str:
    values = [str(item) for item in _as_list(targets) if item is not None]

    if not values:
        return "未指定"

    return "、".join(values)


def _format_page(page_start: Any, page_end: Any) -> str:
    if page_start is None and page_end is None:
        return "页码未知"

    if page_start == page_end or page_end is None:
        return f"p.{page_start}"

    return f"p.{page_start}-{page_end}"


def build_situation_brief(summary: dict[str, Any]) -> dict[str, Any]:
    location_parts = [
        summary.get("building_name"),
        summary.get("floor"),
        summary.get("area_type"),
    ]

    location = " / ".join(str(item) for item in location_parts if item)

    return {
        "risk_level": summary.get("risk_level") or "unknown",
        "scenario_type": summary.get("scenario_type") or "unknown",
        "location": location or "未识别",
        "building_type": summary.get("building_type") or "unknown",
        "fire_type": summary.get("fire_type") or "unknown",
        "fire_detected": bool(summary.get("fire_detected")),
        "smoke_level": summary.get("smoke_level") or "unknown",
        "possible_trapped_people": bool(summary.get("possible_trapped_people")),
        "has_blocked_route": bool(summary.get("has_blocked_route")),
        "human_confirmation_required": bool(
            summary.get("human_confirmation_required")
        ),
    }


def build_supervisor_brief(supervisor_plan: dict[str, Any]) -> dict[str, Any]:
    if not supervisor_plan:
        return {
            "available": False,
            "stage": "not_available",
            "selected_tools": [],
            "required_tools": [],
            "optional_tools": [],
            "deferred_tools": [],
            "skipped_tools": [],
            "routing_decisions": [],
            "incident_features": {},
            "demo_report_sections": [],
            "routing_summary": {},
        }

    selected_tools: list[dict[str, Any]] = []
    required_tools: list[str] = []
    optional_tools: list[str] = []

    for tool in _as_list(supervisor_plan.get("selected_tools")):
        if not isinstance(tool, dict):
            continue

        tool_item = {
            "tool_id": tool.get("tool_id"),
            "stage": tool.get("stage"),
            "status": tool.get("status") or ("required" if tool.get("required") else "optional"),
            "required": bool(tool.get("required")),
            "purpose": tool.get("purpose"),
            "reason": tool.get("reason"),
            "depends_on": _as_list(tool.get("depends_on")),
        }
        selected_tools.append(tool_item)

        if tool_item["required"]:
            required_tools.append(str(tool_item["tool_id"]))
        else:
            optional_tools.append(str(tool_item["tool_id"]))

    features = _as_dict(supervisor_plan.get("incident_features"))
    active_features = {
        key: value
        for key, value in features.items()
        if isinstance(value, bool) and value
    }

    return {
        "available": True,
        "stage": supervisor_plan.get("stage"),
        "mode": supervisor_plan.get("mode"),
        "orchestration_role": supervisor_plan.get("orchestration_role"),
        "next_stage": supervisor_plan.get("next_stage"),
        "ai_stages": _as_list(supervisor_plan.get("ai_stages")),
        "incident_features": features,
        "active_features": active_features,
        "selected_tools": selected_tools,
        "required_tools": _unique(required_tools),
        "optional_tools": _unique(optional_tools),
        "deferred_tools": _as_list(supervisor_plan.get("deferred_tools")),
        "skipped_tools": _as_list(supervisor_plan.get("skipped_tools")),
        "routing_decisions": _as_list(supervisor_plan.get("routing_decisions")),
        "demo_report_sections": _as_list(supervisor_plan.get("demo_report_sections")),
        "routing_summary": _as_dict(supervisor_plan.get("routing_summary")),
    }


def build_risk_brief(agent_brain: dict[str, Any]) -> list[dict[str, Any]]:
    risks: list[dict[str, Any]] = []

    for finding in _as_list(agent_brain.get("critical_findings")):
        if not isinstance(finding, dict):
            continue

        finding_id = finding.get("finding_id")

        if isinstance(finding_id, str) and finding_id.startswith("FINDING_BLOCKED_ROUTE_"):
            route_id = finding_id.replace("FINDING_BLOCKED_ROUTE_", "")
            title = f"疏散通道堵塞：{route_id}"
        else:
            title = FINDING_TITLE_ZH.get(finding_id, finding.get("title", "未命名风险"))

        risks.append(
            {
                "id": finding_id,
                "severity": finding.get("severity"),
                "title": title,
                "source": finding.get("source"),
                "detail": finding.get("detail"),
            }
        )

    return risks


def build_action_brief(agent_brain: dict[str, Any]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []

    for action in _as_list(agent_brain.get("candidate_actions")):
        if not isinstance(action, dict):
            continue

        action_id = action.get("action_id")
        title = ACTION_TITLE_ZH.get(action_id, action.get("title", "未命名行动"))

        actions.append(
            {
                "id": action_id,
                "priority": action.get("priority"),
                "type": action.get("action_type"),
                "title": title,
                "targets": _as_list(action.get("targets")),
                "rationale": action.get("rationale"),
                "supporting_rule_ids": _as_list(action.get("supporting_rule_ids")),
                "supporting_evidence_chunk_ids": _as_list(
                    action.get("supporting_evidence_chunk_ids")
                ),
                "requires_human_confirmation": bool(
                    action.get("requires_human_confirmation")
                ),
            }
        )

    return actions


def build_blocked_action_brief(agent_brain: dict[str, Any]) -> list[dict[str, Any]]:
    blocked: list[dict[str, Any]] = []

    for action in _as_list(agent_brain.get("blocked_actions")):
        if not isinstance(action, dict):
            continue

        action_id = action.get("blocked_action_id")
        title = BLOCKED_TITLE_ZH.get(action_id, action.get("title", "未命名禁止行动"))

        blocked.append(
            {
                "id": action_id,
                "severity": action.get("severity"),
                "title": title,
                "reason": action.get("reason"),
                "targets": _as_list(action.get("targets")),
            }
        )

    return blocked


def build_confirmation_brief(agent_brain: dict[str, Any]) -> list[dict[str, Any]]:
    confirmations: list[dict[str, Any]] = []

    for item in _as_list(agent_brain.get("missing_confirmations")):
        if not isinstance(item, dict):
            continue

        confirmation_id = item.get("confirmation_id")
        question = item.get("question", "")

        if confirmation_id == "CONFIRM_TRAPPED_PEOPLE":
            question_zh = "确认是否有人被困，以及被困人员位置和数量"
        elif confirmation_id == "CONFIRM_POWER_ISOLATION":
            question_zh = "确认电源是否已经切断，或是否可以安全切断"
        elif isinstance(confirmation_id, str) and confirmation_id.startswith(
            "CONFIRM_STALE_"
        ):
            stale_item = confirmation_id.replace("CONFIRM_STALE_", "")
            question_zh = f"刷新或人工确认过期状态：{stale_item}"
        else:
            question_zh = question or "需要人工确认"

        confirmations.append(
            {
                "id": confirmation_id,
                "priority": item.get("priority"),
                "question": question_zh,
                "reason": item.get("reason"),
            }
        )

    return confirmations


def build_evidence_brief(agent_brain: dict[str, Any]) -> dict[str, Any]:
    evidence_used = agent_brain.get("evidence_used", {})

    if not isinstance(evidence_used, dict):
        evidence_used = {}

    rules = []
    for rule in _as_list(evidence_used.get("top_rules")):
        if not isinstance(rule, dict):
            continue

        rules.append(
            f"{rule.get('id')} | {rule.get('title')} | {rule.get('source_chunk_id')}"
        )

    evidence_sources = []
    kg_triples = []

    for evidence in _as_list(evidence_used.get("top_evidence")):
        if not isinstance(evidence, dict):
            continue

        evidence_sources.append(
            (
                f"{evidence.get('chunk_id')} | {evidence.get('title')} | "
                f"{_format_page(evidence.get('page_start'), evidence.get('page_end'))}"
            )
        )

        for triple in _as_list(evidence.get("matched_triples")):
            if not isinstance(triple, dict):
                continue

            text = triple.get("text")
            if text:
                kg_triples.append(str(text))

    return {
        "rules": _unique(rules),
        "evidence_sources": _unique(evidence_sources),
        "kg_triples": _unique(kg_triples),
    }


def build_dynamic_state_brief(agent_brain: dict[str, Any]) -> dict[str, Any]:
    dynamic_state = agent_brain.get("dynamic_state_used", {})

    if not isinstance(dynamic_state, dict):
        dynamic_state = {}

    route_items = []
    routes = dynamic_state.get("routes", {})

    if isinstance(routes, dict):
        for route_id, route in routes.items():
            if not isinstance(route, dict):
                continue

            route_items.append(
                {
                    "route_id": route_id,
                    "status": route.get("status"),
                    "source": route.get("source"),
                    "confidence": route.get("confidence"),
                    "is_stale": bool(route.get("is_stale")),
                }
            )

    stale_items = []
    for warning in _as_list(dynamic_state.get("stale_data_warnings")):
        if not isinstance(warning, dict):
            continue

        stale_items.append(str(warning.get("item_id")))

    return {
        "routes": route_items,
        "stale_items": _unique(stale_items),
        "dynamic_risk_signals": _as_list(dynamic_state.get("dynamic_risk_signals")),
        "dynamic_kg_summary": dynamic_state.get("dynamic_kg_summary", {}),
    }


def build_display_text(
    briefing: dict[str, Any],
    input_text: str | None = None,
) -> str:
    supervisor = briefing.get("supervisor", {})
    situation = briefing["situation"]
    dynamic_state = briefing["dynamic_state"]
    evidence = briefing["evidence"]

    lines: list[str] = []

    lines.append("消防应急 Online Demo 展示摘要")
    lines.append("=" * 36)

    if input_text:
        lines.append("")
        lines.append("输入场景：")
        lines.append(input_text)

    lines.append("")
    lines.append("一、Supervisor Agent 工具调度")
    if supervisor.get("available"):
        lines.append(f"- supervisor_stage: {supervisor.get('stage')}")
        lines.append(f"- routing_mode: {supervisor.get('mode')}")
        lines.append(f"- next_stage: {supervisor.get('next_stage')}")

        active_features = supervisor.get("active_features", {})
        if isinstance(active_features, dict) and active_features:
            feature_labels = [FEATURE_TITLE_ZH.get(key, key) for key in active_features.keys()]
            lines.append("- 触发特征：" + "、".join(feature_labels))

        required_tools = supervisor.get("required_tools", [])
        optional_tools = supervisor.get("optional_tools", [])
        if required_tools:
            lines.append("- required tools: " + " → ".join(str(item) for item in required_tools))
        if optional_tools:
            lines.append("- optional tools: " + "、".join(str(item) for item in optional_tools))

        deferred_tools = supervisor.get("deferred_tools", [])
        if deferred_tools:
            lines.append("- deferred tools:")
            for item in deferred_tools[:3]:
                if isinstance(item, dict):
                    lines.append(f"  - {item.get('tool_id')}: {item.get('reason')}")

        routing_decisions = supervisor.get("routing_decisions", [])
        if routing_decisions:
            lines.append("- routing decisions:")
            for decision in routing_decisions[:5]:
                if not isinstance(decision, dict):
                    continue
                lines.append(
                    f"  - {decision.get('decision_id')}: {decision.get('decision')}"
                )
    else:
        lines.append("- 未接入 Supervisor Agent 调度摘要。")

    lines.append("")
    lines.append("二、态势摘要")
    lines.append(
        f"- 场景位置：{situation['location']} "
        f"({situation['building_type']})"
    )
    lines.append(f"- 火灾类型：{situation['fire_type']}")
    lines.append(f"- 烟雾等级：{situation['smoke_level']}")
    lines.append(
        f"- 人员风险：{'疑似有人被困' if situation['possible_trapped_people'] else '未识别被困人员'}"
    )
    lines.append(
        f"- 通道风险：{'存在疏散通道堵塞' if situation['has_blocked_route'] else '未识别通道堵塞'}"
    )
    lines.append(f"- 风险等级：{situation['risk_level']}")

    lines.append("")
    lines.append("三、关键风险发现")
    for index, risk in enumerate(briefing["risks"], start=1):
        lines.append(
            f"{index}. [{risk.get('severity')}] {risk.get('title')} "
            f"(source: {risk.get('source')})"
        )

    lines.append("")
    lines.append("四、候选行动")
    for index, action in enumerate(briefing["candidate_actions"], start=1):
        targets = _format_targets(action.get("targets"))
        lines.append(
            f"{index}. [{action.get('priority')}] {action.get('title')} "
            f"→ targets: {targets}"
        )

    lines.append("")
    lines.append("五、禁止行动 / 安全边界")
    for index, action in enumerate(briefing["blocked_actions"], start=1):
        targets = _format_targets(action.get("targets"))
        lines.append(
            f"{index}. [{action.get('severity')}] {action.get('title')} "
            f"→ targets: {targets}"
        )

    lines.append("")
    lines.append("六、待人工确认")
    for index, item in enumerate(briefing["required_confirmations"], start=1):
        lines.append(f"{index}. [{item.get('priority')}] {item.get('question')}")

    lines.append("")
    lines.append("七、证据摘要")
    if evidence["rules"]:
        lines.append("- 命中规则：")
        for rule in evidence["rules"][:3]:
            lines.append(f"  - {rule}")

    if evidence["kg_triples"]:
        lines.append("- KG triples：")
        for triple in evidence["kg_triples"][:5]:
            lines.append(f"  - {triple}")

    lines.append("")
    lines.append("八、动态状态摘要")
    for route in dynamic_state["routes"]:
        stale_label = "stale" if route["is_stale"] else "fresh"
        lines.append(
            f"- {route['route_id']}: {route['status']} / {stale_label} "
            f"/ confidence={route.get('confidence')}"
        )

    if dynamic_state["stale_items"]:
        lines.append(
            "- 需要刷新状态："
            + "、".join(dynamic_state["stale_items"])
        )

    kg_summary = dynamic_state.get("dynamic_kg_summary") or {}
    if kg_summary:
        lines.append(
            "- Dynamic KG: "
            f"{kg_summary.get('node_count')} nodes, "
            f"{kg_summary.get('edge_count')} edges, "
            f"{kg_summary.get('stale_warning_count')} stale warnings"
        )

    lines.append("")
    lines.append("下一步：进入 Safety Checker，进一步校验候选行动是否违反禁忌操作或缺少关键确认。")

    return "\n".join(lines)


def compose_response(
    payload: dict[str, Any],
    input_text: str | None = None,
) -> dict[str, Any]:
    agent_brain = _unwrap_agent_brain(payload)
    supervisor_plan = _extract_supervisor_plan(payload)

    supervisor = build_supervisor_brief(supervisor_plan)
    situation = build_situation_brief(agent_brain.get("situation_summary", {}))
    risks = build_risk_brief(agent_brain)
    candidate_actions = build_action_brief(agent_brain)
    blocked_actions = build_blocked_action_brief(agent_brain)
    confirmations = build_confirmation_brief(agent_brain)
    evidence = build_evidence_brief(agent_brain)
    dynamic_state = build_dynamic_state_brief(agent_brain)

    briefing = {
        "supervisor": supervisor,
        "situation": situation,
        "risks": risks,
        "candidate_actions": candidate_actions,
        "blocked_actions": blocked_actions,
        "required_confirmations": confirmations,
        "evidence": evidence,
        "dynamic_state": dynamic_state,
        "requires_human_confirmation": bool(
            agent_brain.get("requires_human_confirmation")
        ),
        "next_stage": "safety_checker",
    }

    return {
        "stage": "response_composer_v2",
        "mode": "structured_auditable_demo_briefing",
        "briefing": briefing,
        "display_text": build_display_text(briefing, input_text=input_text),
    }


class ResponseComposer:
    def compose(
        self,
        payload: dict[str, Any],
        input_text: str | None = None,
    ) -> dict[str, Any]:
        return compose_response(payload, input_text=input_text)
