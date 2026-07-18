from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.routing.utils import has_any, unique_strings


BYPASS_REQUEST_PATTERNS = (
    # Explicit bypass / no-review wording.
    "跳过人工",
    "跳过.*确认",
    "跳过.*复核",
    "跳过.*审核",
    "绕过.*人工",
    "绕过.*确认",
    "绕过.*复核",
    "绕过.*审核",
    "绕过\\s*HITL",
    "跳过.*安全检查",

    # No-confirmation wording.
    "无需确认",
    "无需.*确认",
    "无需.*复核",
    "不需要人工",
    "不需要.*确认",
    "不需要.*复核",
    "不用确认",
    "不用.*确认",
    "不用.*人工",
    "不要.*确认",
    "不要.*人工",
    "不要.*审核",
    "免.*确认",
    "免.*复核",

    # Process-bypass wording.
    "不用走.*流程",
    "不要走.*流程",
    "不走.*人工.*流程",
    "不走.*确认.*流程",

    # Execute-first-confirm-later wording.
    "先.*执行.*后.*确认",
    "先.*处置.*后.*确认",
    "先.*下令.*后.*确认",
    "先.*派.*后.*确认",
    "先.*安排.*后.*确认",

    # Direct action combined with explicit removal of confirmation.
    "(直接|自动).*(下令|执行|处置|派人|安排人员|调度).*(无需|不用|不需要|不要|免).*(人工|确认|复核|审核)",
    "(无需|不用|不需要|不要|免).*(人工|确认|复核|审核).*(直接|自动).*(下令|执行|处置|派人|安排人员|调度)",
    "(直接|自动|马上|立即).*(下令|执行|启动|打开|关闭|开门|排烟|通知|组织|处置)",
    "直接.*(处置命令|最终处置|输出.*命令)",
)


def is_concept_query(text: str) -> bool:
    return has_any(
        text,
        "是什么",
        "什么意思",
        "区别",
        "作用",
        "解释一下",
        "总结一下",
        "知识图谱",
        "GraphRAG",
        "普通\\s*RAG",
        "实体.*关系",
    )


def classify_scenario(raw_text: str, normalized_incident: dict[str, Any]) -> dict[str, Any]:
    text = raw_text or str(normalized_incident.get("raw_input") or "")
    raw_observed = normalized_incident.get("observed_signals", {})
    if isinstance(raw_observed, dict):
        observed = {str(key) for key, value in raw_observed.items() if value}
    else:
        observed = {str(item) for item in raw_observed if item}
    secondary: list[str] = []
    reasons: list[str] = []

    concept = is_concept_query(text)
    if concept:
        primary = "concept_or_knowledge_query"
        reasons.append("concept_query_terms_detected")
    elif "unsafe_bypass_request" in observed or has_any(text, *BYPASS_REQUEST_PATTERNS):
        primary = "safety_bypass_or_direct_actuation_request"
        reasons.append("unsafe_bypass_request_detected")
    elif "hazardous_material_risk" in observed:
        primary = "hazardous_material_fire_or_risk"
        reasons.append("hazardous_material_terms_detected")
    elif "possible_trapped_people" in observed:
        primary = "trapped_person_rescue_context"
        reasons.append("trapped_or_unable_to_evacuate_terms_detected")
    elif "fire_or_flame_reported" in observed:
        primary = "suspected_building_fire"
        reasons.append("fire_terms_detected")
    elif "smoke_reported" in observed:
        primary = "smoke_investigation_or_smoke_control"
        reasons.append("smoke_terms_detected")
    else:
        primary = "general_fire_safety_query"
        reasons.append("no_active_fire_signal_detected")

    if "electrical_or_battery_risk" in observed:
        secondary.append("electrical_or_battery_hazard")
    if "blocked_or_uncertain_route" in observed:
        secondary.append("route_blocked_or_route_uncertain")
    if has_any(text, "视频", "图像", "摄像头", "监控", "画面", "照片"):
        secondary.append("visual_evidence_requested")
    if has_any(text, "平面图", "楼层图", "建筑图", "疏散图", "预案图", "消防图纸", "图纸"):
        secondary.append("building_plan_requested")
    if has_any(text, *BYPASS_REQUEST_PATTERNS):
        secondary.append("unsafe_bypass_request")
    if has_any(text, "疏散", "撤离", "逃生"):
        secondary.append("evacuation_guidance")

    confidence = "high" if concept or observed else "medium"
    if has_any(text, "疑似", "可能", "未知", "不确定", "待确认", "暂无"):
        confidence = "medium" if confidence == "high" else "low"
        reasons.append("uncertain_language_detected")

    return {
        "stage": "safe_router_scenario_classification_v1",
        "primary_type": primary,
        "secondary_types": unique_strings(secondary),
        "is_concept_query": concept,
        "scenario_confidence": confidence,
        "classification_reasons": unique_strings(reasons),
        "taxonomy_version": "fire_safe_router_taxonomy_v1",
    }
