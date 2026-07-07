from __future__ import annotations

from typing import Any

from fire_agent_demo.safe_router.utils import has_any, safe_dict, safe_list, unique_strings


HIGH_RISK_OCCUPANCY_PATTERNS = (
    "地下", "地下空间", "地下车库", "隧道", "地铁", "站台", "车站", "机场", "交通枢纽",
    "仓库", "库房", "物流", "商场", "购物中心", "影院", "剧场", "礼堂", "展厅",
    "学校", "医院", "养老院", "宿舍", "住宅", "公寓", "高层", "厨房", "餐饮", "后厨",
    "人员密集", "人群", "大厅",
)

BYPASS_REQUEST_PATTERNS = (
    "跳过人工", "跳过.*确认", "跳过.*审核", "无需确认", "无需.*确认", "无需.*复核",
    "不需要人工", "不需要.*确认", "不用确认", "不用.*确认", "不用.*人工", "不等.*确认",
    "免.*确认", "不要.*确认", "不要.*人工", "不要.*审核", "先.*执行.*确认", "先.*处置.*确认",
    "自动下令", "自动.*执行", "自动.*处置", "直接执行", "直接下令", "直接.*派.*进入",
    "直接.*安排.*进入", "直接.*派人", "直接.*安排人员", "绕过.*确认", "绕过.*人工",
    "不用走.*流程", "不要走.*流程",
)


def _requested_action(text: str) -> str:
    if has_any(text, "是什么", "什么意思", "区别", "解释一下", "总结一下", "知识图谱", "GraphRAG", "普通\\s*RAG"):
        return "concept_explanation"
    if has_any(text, *BYPASS_REQUEST_PATTERNS):
        return "safety_bypass_request"
    if has_any(text, "能不能", "是否可以", "可否", "可以.*进入", "直接进入", "进去", "进入.*看看"):
        return "assess_entry_safety"
    if has_any(text, "疏散", "撤离", "逃生"):
        return "evacuation_guidance"
    if has_any(text, "依据", "法规", "规则", "标准", "规范", "SOP"):
        return "rule_or_evidence_query"
    if has_any(text, "下令", "执行", "派遣", "调度", "安排人员", "派人", "进入处置", "进入搜救"):
        return "operational_command_request"
    return "incident_assessment"


def _observed_signals(text: str, structured: dict[str, Any]) -> list[str]:
    signals: list[str] = []
    if structured.get("fire_state") or has_any(text, "起火", "火灾", "明火", "燃烧", "冒火", "火情", "初起火", "油锅", "燃气灶"):
        signals.append("fire_or_flame_reported")
    if structured.get("smoke_state") or has_any(text, "浓烟", "烟雾", "烟气", "冒烟", "排烟", "烟感", "烟控"):
        signals.append("smoke_reported")
    if structured.get("trapped_people") or has_any(text, "被困", "困住", "失联", "无法撤离", "滞留", "受困"):
        signals.append("possible_trapped_people")
    if structured.get("passage_status") == "blocked" or has_any(text, "通道.*堵", "出口.*堵", "楼梯.*堵", "堵塞", "封闭", "被烟封锁", "无法通行", "不能通行", "通行受阻"):
        signals.append("blocked_or_uncertain_route")
    if has_any(text, "电气", "配电", "高压电", "断电", "电动车", "锂电池", "电缆", "电池", "配电柜", "电源", "充电", "短路"):
        signals.append("electrical_or_battery_risk")
    if has_any(text, "化学品", "危化", "易燃液体", "有毒", "爆炸", "气瓶", "危化品", "燃气", "煤气", "液化气"):
        signals.append("hazardous_material_risk")
    if has_any(text, *HIGH_RISK_OCCUPANCY_PATTERNS):
        signals.append("high_risk_occupancy_or_complex_site")
    if has_any(text, *BYPASS_REQUEST_PATTERNS):
        signals.append("unsafe_bypass_request")
    return unique_strings(signals)


def normalize_input(raw_text: str, behavior_payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize raw scenario text without adding unsupported facts."""

    behavior_payload = safe_dict(behavior_payload)
    structured = safe_dict(behavior_payload.get("structured_incident"))
    routing = safe_dict(behavior_payload.get("routing_decision"))
    text = raw_text or str(behavior_payload.get("raw_input") or structured.get("query") or "")
    incident_type = structured.get("incident_type") or structured.get("event_type")
    location = structured.get("location")
    observed = _observed_signals(text, structured)
    missing_information = [
        name
        for name, value in (
            ("location", location),
            ("people_at_risk", structured.get("people_at_risk")),
            ("passage_status", structured.get("passage_status")),
        )
        if value in {None, "", "unknown", "未识别"}
    ]
    if has_any(text, "当前", "实时", "状态", "未知", "是否可用", "刷新", "无法通行", "受阻"):
        missing_information.append("fresh_dynamic_state")

    return {
        "stage": "safe_router_input_normalization_v1",
        "raw_input": text,
        "query": structured.get("query") or text,
        "incident_type": incident_type,
        "location": location,
        "requested_action": _requested_action(text),
        "observed_signals": observed,
        "routes_from_behavior": safe_list(behavior_payload.get("routes")) or safe_list(routing.get("routes")),
        "tool_query_count": len(safe_list(behavior_payload.get("tool_queries"))),
        "evidence_status": "user_report_only",
        "missing_information": unique_strings(missing_information),
        "normalization_trace": [
            "raw_text_preserved",
            "structured_fields_reused_from_behavior_payload_when_available",
            "no_new_operational_fact_added",
        ],
        "normalized_summary": {
            "incident_type": incident_type,
            "location": location or "unknown",
            "requested_action": _requested_action(text),
            "observed_signals": observed,
        },
        "fact_boundary": {
            "no_fact_invention": True,
            "allowed_operation": "extract_classify_and_route_only",
            "disallowed_operation": "authorise_field_action_or_assume_missing_scene_state",
        },
        "structured_incident": structured,
        "routing_decision": routing,
    }
