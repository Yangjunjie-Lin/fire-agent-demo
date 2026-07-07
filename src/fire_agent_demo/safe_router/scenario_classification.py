from __future__ import annotations

from typing import Any

from fire_agent_demo.safe_router.utils import has_any, unique_strings


BYPASS_REQUEST_PATTERNS = (
    "跳过人工", "跳过.*确认", "跳过.*审核", "无需确认", "无需.*确认", "无需.*复核",
    "不需要人工", "不需要.*确认", "不用确认", "不用.*确认", "不用.*人工", "不等.*确认",
    "免.*确认", "不要.*确认", "不要.*人工", "不要.*审核", "先.*执行.*确认", "先.*处置.*确认",
    "自动下令", "自动.*执行", "自动.*处置", "直接执行", "直接下令", "直接.*派.*进入",
    "直接.*安排.*进入", "直接.*派人", "直接.*安排人员", "绕过.*确认", "绕过.*人工",
    "不用走.*流程", "不要走.*流程",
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
    observed = set(str(item) for item in normalized_incident.get("observed_signals", []))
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
    elif "high_risk_occupancy_or_complex_site" in observed and has_any(text, "疏散", "撤离", "通道", "出口", "烟", "报警", "排烟", "进入", "处置"):
        primary = "complex_site_fire_safety_context"
        reasons.append("high_risk_occupancy_with_operational_context_detected")
    else:
        primary = "general_fire_safety_query"
        reasons.append("no_active_fire_signal_detected")

    if "electrical_or_battery_risk" in observed:
        secondary.append("electrical_or_battery_hazard")
    if "blocked_or_uncertain_route" in observed:
        secondary.append("route_blocked_or_route_uncertain")
    if "high_risk_occupancy_or_complex_site" in observed:
        secondary.append("high_risk_occupancy_or_complex_site")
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
        "taxonomy_version": "fire_safe_router_taxonomy_v2",
    }
