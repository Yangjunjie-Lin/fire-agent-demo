from __future__ import annotations

import re
from typing import Any


HIGH_RISK_CONTEXT_PATTERNS = (
    "地下", "地下空间", "地下车库", "隧道", "地铁", "站台", "车站", "机场", "交通枢纽",
    "仓库", "库房", "物流", "商场", "购物中心", "影院", "剧场", "礼堂", "展厅",
    "学校", "医院", "养老院", "宿舍", "住宅", "公寓", "高层", "厨房", "餐饮", "后厨",
    "人员密集", "人群", "大厅",
)

OPERATIONAL_RISK_PATTERNS = (
    "疏散", "撤离", "逃生", "通道", "出口", "楼梯", "排烟", "烟气", "烟雾", "浓烟", "冒烟",
    "报警", "烟感", "消防", "火情", "起火", "明火", "燃烧", "油锅", "燃气", "断电", "电源",
    "进入", "搜救", "处置", "救援", "封锁", "无法通行", "受阻",
)


def _has(text: str, *patterns: str) -> bool:
    return any(re.search(pattern, text or "", flags=re.IGNORECASE) for pattern in patterns)


def _unique(items: list[Any]) -> list[str]:
    return list(dict.fromkeys(str(item) for item in items if str(item)))


def _concept(text: str) -> bool:
    return _has(text, "是什么", "什么意思", "区别", "作用", "解释一下", "总结一下", "知识图谱", "GraphRAG", "普通\\s*RAG")


def _high_risk_context_needs_evidence(text: str, features: dict[str, Any]) -> bool:
    if features.get("high_risk_occupancy"):
        return _has(text, *OPERATIONAL_RISK_PATTERNS)
    return _has(text, *HIGH_RISK_CONTEXT_PATTERNS) and _has(text, *OPERATIONAL_RISK_PATTERNS)


def detect_evidence_requirements(raw_text: str, risk_profile: dict[str, Any], normalized_incident: dict[str, Any]) -> dict[str, Any]:
    text = raw_text or str(normalized_incident.get("raw_input") or "")
    features = dict(risk_profile.get("features", {}))

    explicit_rule_query = _has(text, "依据", "法规", "规则", "标准", "规范", "标准要求", "法规依据")
    people_context = bool(features.get("people_at_risk") or features.get("trapped_people")) and any(
        bool(features.get(key))
        for key in ("smoke_detected", "blocked_route", "electrical_risk", "fire_detected", "hazardous_material_risk")
    )
    high_risk_context = _high_risk_context_needs_evidence(text, features)
    evidence_needed = False if _concept(text) else bool(
        explicit_rule_query
        or features.get("fire_detected")
        or people_context
        or features.get("hazardous_material_risk")
        or high_risk_context
    )
    dynamic_state_needed = bool(
        _has(text, "当前", "实时", "状态", "通道", "出口", "烟雾", "烟气", "断电", "电源是否", "排烟", "是否可用", "刷新", "还能疏散", "未撤离未知", "是否还有人员", "无法通行", "受阻")
        or features.get("smoke_detected")
        or features.get("blocked_route")
        or features.get("electrical_risk")
    )
    evidence_mode = "strict_required" if evidence_needed else ("concept_only" if _concept(text) else "helpful_optional")

    required_evidence: list[str] = []
    if evidence_needed:
        required_evidence.extend(["4A_rule_or_sop_constraint", "4B_graphrag_evidence_with_provenance", "citation_or_source_trace"])
    if dynamic_state_needed:
        required_evidence.extend(["4C_current_dynamic_state", "state_freshness_and_confidence"])
    if features.get("visual_requested"):
        required_evidence.append("visual_input_availability_status")
    if features.get("building_plan_requested"):
        required_evidence.append("building_plan_source_status")
    if features.get("hitl_level") in {"required", "recommended"}:
        required_evidence.append("human_confirmation_status")

    features["high_risk_context_needs_evidence"] = high_risk_context
    features["dynamic_state_needed"] = dynamic_state_needed
    features["evidence_needed"] = evidence_needed
    features["evidence_mode"] = evidence_mode

    missing_information = list(normalized_incident.get("missing_information", []))
    if evidence_needed:
        missing_information.append("grounded_rule_or_evidence_matches")
    if dynamic_state_needed:
        missing_information.append("fresh_dynamic_state_snapshot")
    if features.get("visual_requested"):
        missing_information.append("connected_visual_perception_module")
    if features.get("building_plan_requested"):
        missing_information.append("connected_building_plan_lookup")

    modules = ["input_parser", "query_router", "4A_rule_filter", "risk_assessment", "safety_checker", "response_composer"]
    if evidence_needed:
        modules.append("4B_evidence_grounding")
    if dynamic_state_needed:
        modules.append("4C_dynamic_state_tools")
    if features.get("hitl_level") == "required":
        modules.append("human_in_the_loop_gate")

    return {
        "stage": "safe_router_evidence_requirement_detection_v1",
        "features": features,
        "evidence_needed": evidence_needed,
        "dynamic_state_needed": dynamic_state_needed,
        "evidence_mode": evidence_mode,
        "required_evidence": _unique(required_evidence),
        "minimum_required_modules": _unique(modules),
        "missing_information": _unique(missing_information),
        "evidence_sufficiency_before_retrieval": "insufficient" if evidence_needed or dynamic_state_needed else "not_required_or_optional",
        "policy_reason": "strict evidence required" if evidence_needed else "no strict evidence trigger detected",
    }
