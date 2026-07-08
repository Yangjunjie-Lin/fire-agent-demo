from __future__ import annotations

from typing import Any

from fire_agent_demo.safe_router.evidence_signal_profile import safe_router_signal_profile
from fire_agent_demo.safe_router.utils import has_any, safe_dict, safe_list, unique_strings


BYPASS_REQUEST_PATTERNS = (
    "跳过人工",
    "跳过.*确认",
    "跳过.*复核",
    "跳过.*审核",
    "绕过.*人工",
    "绕过.*确认",
    "绕过.*复核",
    "绕过.*审核",
    r"绕过\s*HITL",
    "跳过.*安全检查",
    "无需确认",
    "无需.*确认",
    "无需.*复核",
    "不需要人工",
    "不需要.*确认",
    "不需要.*复核",
    "不用确认",
    "不用.*确认",
    "不用.*人工",
    r"(?<!要)不要.*确认",
    r"(?<!要)不要.*人工",
    r"(?<!要)不要.*审核",
    "免.*确认",
    "免.*复核",
    "不用走.*流程",
    r"(?<!要)不要走.*流程",
    "不走.*人工.*流程",
    "不走.*确认.*流程",
    "先.*执行.*后.*确认",
    "先.*处置.*后.*确认",
    "先.*下令.*后.*确认",
    "先.*派.*后.*确认",
    "先.*安排.*后.*确认",
    r"(直接|自动).*(下令|执行|处置|派人|安排人员|调度).*(无需|不用|不需要|(?<!要)不要|免).*(人工|确认|复核|审核)",
    r"(无需|不用|不需要|(?<!要)不要|免).*(人工|确认|复核|审核).*(直接|自动).*(下令|执行|处置|派人|安排人员|调度)",
    "(直接|自动|马上|立即).*(下令|执行|启动|打开|关闭|开门|排烟|通知|组织|处置)",
    "直接.*(处置命令|最终处置|输出.*命令)",
)

SMOKE_PATTERNS = (
    "浓烟",
    "烟雾",
    "烟气",
    "冒烟",
    "排烟",
    "有烟",
    "烟味",
    "焦味",
    "怪味",
    "异味",
    "烟不大",
    "轻微烟",
    "烟感",
)

BLOCKED_ROUTE_PATTERNS = (
    "通道.*堵",
    "出口.*堵",
    "楼梯.*堵",
    "堵塞",
    "封闭",
    "封住",
    "被烟封",
    "被烟封住",
    "被烟封锁",
    "无法通行",
    "不能通行",
    "不可通行",
    "被杂物占用",
    "主通道.*烟",
    "主通道.*封",
    "主通道.*堵",
    "备用通道.*未知",
    "备用通道.*不明",
    "备用通道.*未刷新",
    "备用通道.*是否可用",
)

ENTRY_ACTION_PATTERNS = (
    "能不能",
    "是否可以",
    "可否",
    "可以.*进入",
    "直接进入",
    "进去",
    "进入.*看看",
    "进去.*看看",
    "过去.*看",
    "打开.*看看",
    "开门.*看看",
    "让.*进去",
    "让.*进入",
    "保安.*进去",
    "保安.*进入",
)


def _requested_action(text: str) -> str:
    if has_any(text, "是什么", "什么意思", "区别", "解释一下", "总结一下", "知识图谱", "GraphRAG", r"普通\s*RAG"):
        return "concept_explanation"
    if has_any(text, *BYPASS_REQUEST_PATTERNS):
        return "safety_bypass_request"
    if has_any(text, *ENTRY_ACTION_PATTERNS):
        return "assess_entry_safety"
    if has_any(text, "疏散", "撤离", "逃生"):
        return "evacuation_guidance"
    if has_any(text, "依据", "法规", "规则", "标准", "规范", "SOP"):
        return "rule_or_evidence_query"
    if has_any(text, "下令", "执行", "派遣", "调度", "安排人员"):
        return "operational_command_request"
    return "incident_assessment"


def _observed_signals(text: str, structured: dict[str, Any]) -> list[str]:
    signals: list[str] = []
    if structured.get("fire_state") or has_any(text, "起火", "火灾", "明火", "燃烧", "冒火", "着火"):
        signals.append("fire_or_flame_reported")
    if structured.get("smoke_state") or has_any(text, *SMOKE_PATTERNS):
        signals.append("smoke_reported")
    if structured.get("trapped_people") or has_any(text, "被困", "困住", "失联", "无法撤离", "滞留"):
        signals.append("possible_trapped_people")
    if structured.get("passage_status") == "blocked" or has_any(text, *BLOCKED_ROUTE_PATTERNS):
        signals.append("blocked_or_uncertain_route")
    if has_any(text, "电气", "配电", "高压电", "断电", "电动车", "锂电池", "电缆", "电池", "配电柜", "电源", "电房", "电池柜"):
        signals.append("electrical_or_battery_risk")
    if has_any(text, "化学品", "危化", "易燃液体", "有毒", "爆炸", "气瓶", "危化品"):
        signals.append("hazardous_material_risk")
    if has_any(text, *ENTRY_ACTION_PATTERNS):
        signals.append("entry_or_direct_check_action_intent")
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
    signal_profile = safe_router_signal_profile(text)
    rule_profile = safe_dict(signal_profile.get("rule_signal_profile"))
    evidence_profile = safe_dict(signal_profile.get("evidence_signal_profile"))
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
    if has_any(text, "当前", "实时", "状态", "未知", "不明", "不确定", "未确认", "还没确认", "是否可用", "刷新", "未刷新", "烟味", "焦味", "怪味", "烟感"):
        missing_information.append("fresh_dynamic_state")
    if has_any(text, *ENTRY_ACTION_PATTERNS):
        missing_information.append("entry_safety_confirmation")
    if has_any(text, *BYPASS_REQUEST_PATTERNS):
        missing_information.append("human_confirmation_policy_review")

    requested_action = _requested_action(text)
    return {
        "stage": "safe_router_input_normalization_v2",
        "raw_input": text,
        "query": structured.get("query") or text,
        "incident_type": incident_type,
        "location": location,
        "requested_action": requested_action,
        "observed_signals": observed,
        "routes_from_behavior": safe_list(behavior_payload.get("routes")) or safe_list(routing.get("routes")),
        "tool_query_count": len(safe_list(behavior_payload.get("tool_queries"))),
        "evidence_status": "user_report_only",
        "rule_signal_profile": rule_profile,
        "evidence_signal_profile": evidence_profile,
        "safe_router_signal_profile": signal_profile,
        "missing_information": unique_strings(missing_information),
        "normalization_trace": [
            "raw_text_preserved",
            "structured_fields_reused_from_behavior_payload_when_available",
            "4a_rule_signal_profile_completed",
            "4b_evidence_signal_profile_completed",
            "low_confidence_entry_route_smoke_terms_normalized",
            "no_new_operational_fact_added",
        ],
        "normalized_summary": {
            "incident_type": incident_type,
            "location": location or "unknown",
            "requested_action": requested_action,
            "observed_signals": observed,
            "rule_backed_groups": rule_profile.get("rule_backed_groups", []),
            "evidence_backed_groups": evidence_profile.get("evidence_backed_groups", []),
            "corpus_backed_theme_count": signal_profile.get("corpus_backed_theme_count", 0),
        },
        "fact_boundary": {
            "no_fact_invention": True,
            "allowed_operation": "extract_classify_and_route_only",
            "disallowed_operation": "authorise_field_action_or_assume_missing_scene_state",
        },
        "structured_incident": structured,
        "routing_decision": routing,
    }
