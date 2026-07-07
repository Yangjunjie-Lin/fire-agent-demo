from __future__ import annotations

import re
from typing import Any


def _has(text: str, *patterns: str) -> bool:
    return any(re.search(pattern, text or "", flags=re.IGNORECASE) for pattern in patterns)


def _unique(items: list[Any]) -> list[str]:
    return list(dict.fromkeys(str(item) for item in items if str(item)))


def _concept(text: str) -> bool:
    return _has(text, "是什么", "什么意思", "区别", "作用", "解释一下", "总结一下", "知识图谱", "GraphRAG", "普通\\s*RAG")


def detect_evidence_requirements(raw_text: str, risk_profile: dict[str, Any], normalized_incident: dict[str, Any]) -> dict[str, Any]:
    text = raw_text or str(normalized_incident.get("raw_input") or "")
    features = dict(risk_profile.get("features", {}))
    evidence_profile_groups = {
        str(group)
        for group in features.get("evidence_profile_groups", [])
        if isinstance(group, str)
    }

    explicit_rule_query = _has(text, "依据", "法规", "规则", "标准", "规范", "标准要求", "法规依据")
    life_safety_blocked_route_context = bool(features.get("blocked_route")) and bool(features.get("people_at_risk")) and (
        "evacuation_or_life_safety" in evidence_profile_groups
        or "high_risk_place_context" in evidence_profile_groups
        or _has(
            text,
            "群众",
            "顾客",
            "学生",
            "工作人员",
            "住户",
            "有人.*被困",
            "被困",
            "被烟封锁",
            "地下商街",
            "商场",
            "学校",
            "写字楼",
            "公寓楼",
        )
    )
    people_context = bool(features.get("people_at_risk")) and any(
        bool(features.get(key))
        for key in ("smoke_detected", "electrical_risk", "fire_detected", "hazardous_material_risk")
    )
    people_context = people_context or life_safety_blocked_route_context
    evidence_needed = False if _concept(text) else bool(explicit_rule_query or features.get("fire_detected") or people_context or features.get("hazardous_material_risk"))
    dynamic_state_needed = bool(
        _has(text, "当前", "实时", "状态", "通道", "出口", "烟雾", "烟气", "断电", "电源是否", "排烟", "是否可用", "刷新", "还能疏散", "未撤离未知", "是否还有人员")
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
