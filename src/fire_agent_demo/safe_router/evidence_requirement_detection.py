from __future__ import annotations

import re
from typing import Any


def _has(text: str, *patterns: str) -> bool:
    return any(re.search(pattern, text or "", flags=re.IGNORECASE) for pattern in patterns)


def _unique(items: list[Any]) -> list[str]:
    return list(dict.fromkeys(str(item) for item in items if str(item)))


def _concept(text: str) -> bool:
    return _has(text, "是什么", "什么意思", "区别", "作用", "解释一下", "总结一下", "知识图谱", "GraphRAG", "普通\\s*RAG")


def _profile_groups(profile: dict[str, Any], key: str) -> set[str]:
    groups = profile.get(key)
    return {str(group) for group in groups} if isinstance(groups, list) else set()


def _input_confidence_level(normalized_incident: dict[str, Any]) -> str:
    adapter = normalized_incident.get("semantic_adapter_stage_1")
    if isinstance(adapter, dict):
        confidence = adapter.get("input_confidence")
        if isinstance(confidence, dict) and confidence.get("level"):
            return str(confidence.get("level"))
    summary = normalized_incident.get("normalized_summary")
    if isinstance(summary, dict) and summary.get("input_confidence_level"):
        return str(summary.get("input_confidence_level"))
    return "unknown"


def _strict_rule_query(text: str) -> bool:
    return _has(text, "依据", "法规", "规则", "标准", "规范", "标准要求", "法规依据", "SOP", "预案", "案例", "类似事故")


def _active_field_context(text: str, features: dict[str, Any]) -> bool:
    return bool(
        features.get("fire_detected")
        or features.get("smoke_detected")
        or features.get("trapped_people")
        or features.get("people_at_risk")
        or features.get("blocked_route")
        or features.get("electrical_risk")
        or features.get("hazardous_material_risk")
        or _has(text, "现场", "当前", "实时", "应急", "处置", "疏散", "撤离")
    )


def _dynamic_dependency(text: str, features: dict[str, Any], input_confidence_level: str) -> bool:
    return bool(
        _has(
            text,
            "当前",
            "实时",
            "状态",
            "通道",
            "出口",
            "烟雾",
            "烟气",
            "断电",
            "电源是否",
            "排烟",
            "是否可用",
            "刷新",
            "还能疏散",
            "未撤离未知",
            "是否还有人员",
            "状态未知",
            "不确定",
            "待确认",
            "暂无",
        )
        or features.get("smoke_detected")
        or features.get("blocked_route")
        or features.get("electrical_risk")
        or (input_confidence_level in {"low", "medium"} and _active_field_context(text, features))
    )


def detect_evidence_requirements(raw_text: str, risk_profile: dict[str, Any], normalized_incident: dict[str, Any]) -> dict[str, Any]:
    text = raw_text or str(normalized_incident.get("raw_input") or "")
    features = dict(risk_profile.get("features", {}))
    rule_profile = normalized_incident.get("rule_signal_profile") if isinstance(normalized_incident.get("rule_signal_profile"), dict) else {}
    evidence_profile = normalized_incident.get("evidence_signal_profile") if isinstance(normalized_incident.get("evidence_signal_profile"), dict) else {}
    rule_profile_groups = _profile_groups(rule_profile, "rule_backed_groups")
    evidence_profile_groups = set(features.get("evidence_profile_groups", [])) | _profile_groups(evidence_profile, "evidence_backed_groups")
    input_confidence_level = _input_confidence_level(normalized_incident)

    explicit_rule_query = _strict_rule_query(text)
    life_safety_blocked_route_context = bool(features.get("blocked_route")) and bool(features.get("people_at_risk")) and (
        "evacuation_or_life_safety" in evidence_profile_groups
        or "blocked_life_route" in evidence_profile_groups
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
    high_severity_rule_signal = float(rule_profile.get("max_rule_signal_severity") or 0.0) >= 0.9
    electrical_or_hazard_evidence = bool(features.get("electrical_risk") or features.get("hazardous_material_risk"))

    evidence_needed = False if _concept(text) else bool(
        explicit_rule_query
        or features.get("fire_detected")
        or people_context
        or features.get("hazardous_material_risk")
        or high_severity_rule_signal
        or "electrical_or_battery_context" in evidence_profile_groups
        or "electrical_or_energy_rule" in rule_profile_groups
    )
    dynamic_state_needed = _dynamic_dependency(text, features, input_confidence_level)

    if input_confidence_level in {"low", "medium"} and _active_field_context(text, features):
        dynamic_state_needed = True
        if features.get("hitl_level") == "optional":
            features["hitl_level"] = "recommended"
        features["human_confirmation_required"] = features.get("hitl_level") == "required"

    evidence_mode = "strict_required" if evidence_needed else ("concept_only" if _concept(text) else "helpful_optional")

    requirement_reasons: list[str] = []
    if explicit_rule_query:
        requirement_reasons.append("explicit_rule_or_sop_query")
    if features.get("fire_detected"):
        requirement_reasons.append("active_or_suspected_fire")
    if people_context:
        requirement_reasons.append("people_or_life_safety_context")
    if electrical_or_hazard_evidence:
        requirement_reasons.append("electrical_or_hazardous_context")
    if high_severity_rule_signal:
        requirement_reasons.append("high_severity_4a_rule_signal")
    if dynamic_state_needed:
        requirement_reasons.append("dynamic_or_uncertain_field_state")
    if input_confidence_level in {"low", "medium"}:
        requirement_reasons.append(f"{input_confidence_level}_input_confidence")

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
    features["rule_profile_groups"] = sorted(rule_profile_groups)
    features["evidence_profile_groups"] = sorted(evidence_profile_groups)
    features["input_confidence_level"] = input_confidence_level
    features["requirement_reasons"] = _unique(requirement_reasons)

    missing_information = list(normalized_incident.get("missing_information", []))
    if evidence_needed:
        missing_information.append("grounded_rule_or_evidence_matches")
    if dynamic_state_needed:
        missing_information.append("fresh_dynamic_state_snapshot")
    if features.get("visual_requested"):
        missing_information.append("connected_visual_perception_module")
    if features.get("building_plan_requested"):
        missing_information.append("connected_building_plan_lookup")
    if input_confidence_level in {"low", "medium"}:
        missing_information.append("stage_1_low_confidence_confirmation")

    modules = ["input_parser", "query_router", "4A_rule_filter", "risk_assessment", "safety_checker", "response_composer"]
    if evidence_needed:
        modules.append("4B_evidence_grounding")
    if dynamic_state_needed:
        modules.append("4C_dynamic_state_tools")
    if features.get("hitl_level") == "required":
        modules.append("human_in_the_loop_gate")

    requirement_confidence = 0.0
    if evidence_needed or dynamic_state_needed:
        signal_confidence = max(
            float(rule_profile.get("profile_confidence") or 0.0),
            float(evidence_profile.get("profile_confidence") or 0.0),
        )
        requirement_confidence = round(min(1.0, 0.55 + signal_confidence * 0.45), 3)

    return {
        "stage": "safe_router_evidence_requirement_detection_v2",
        "features": features,
        "evidence_needed": evidence_needed,
        "dynamic_state_needed": dynamic_state_needed,
        "evidence_mode": evidence_mode,
        "required_evidence": _unique(required_evidence),
        "minimum_required_modules": _unique(modules),
        "missing_information": _unique(missing_information),
        "requirement_reasons": _unique(requirement_reasons),
        "requirement_confidence": requirement_confidence,
        "evidence_sufficiency_before_retrieval": "insufficient" if evidence_needed or dynamic_state_needed else "not_required_or_optional",
        "policy_reason": "; ".join(_unique(requirement_reasons)) if requirement_reasons else "no strict evidence trigger detected",
    }
