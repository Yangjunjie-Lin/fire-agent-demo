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


def _uncertain_fire_question(text: str) -> bool:
    return _has(text, "不确定.*是不是.*着火", "不确定.*是否.*着火", "是不是.*着火", "是否.*着火", "没有火警")


def _building_plan_route_query(text: str, features: dict[str, Any]) -> bool:
    return bool(
        features.get("building_plan_requested")
        and _has(text, "安全出口", "最近出口", "哪条通道", "疏散方向", "是否还能疏散", "出口数量", "当前疏散")
    )


def _active_field_context(text: str, features: dict[str, Any]) -> bool:
    return bool(
        features.get("fire_detected")
        or features.get("smoke_detected")
        or features.get("trapped_people")
        or features.get("people_at_risk")
        or features.get("blocked_route")
        or features.get("electrical_risk")
        or features.get("hazardous_material_risk")
        or features.get("entry_action_intent")
        or _has(text, "现场", "当前", "实时", "应急", "处置", "疏散", "撤离", "进入", "进去", "开门", "打开")
    )


def _hard_dynamic_dependency(text: str, features: dict[str, Any]) -> bool:
    return bool(
        features.get("smoke_detected")
        or features.get("blocked_route")
        or features.get("electrical_risk")
        or _building_plan_route_query(text, features)
    )


def _soft_dynamic_text_cues(text: str) -> bool:
    return _has(
        text,
        "当前",
        "实时",
        "状态",
        "通道",
        "出口",
        "烟雾",
        "烟气",
        "烟味",
        "焦味",
        "烟感",
        "断电",
        "电源是否",
        "排烟",
        "是否可用",
        "刷新",
        "未刷新",
        "还能疏散",
        "未撤离未知",
        "是否还有人员",
        "状态未知",
        "状态不明",
        "不确定",
        "待确认",
        "未确认",
        "不明",
    )


def _dynamic_dependency(text: str, features: dict[str, Any], input_confidence_level: str) -> bool:
    # Backward-compatible aggregate used by callers that do not pass thresholds.
    return bool(
        _hard_dynamic_dependency(text, features)
        or _soft_dynamic_text_cues(text)
    )


def _profile_signal_confidence(
    rule_profile: dict[str, Any],
    evidence_profile: dict[str, Any],
) -> float:
    return max(
        float(rule_profile.get("profile_confidence") or 0.0),
        float(evidence_profile.get("profile_confidence") or 0.0),
    )


def _resolve_safe_router_thresholds(
    runtime_config: Any = None,
    *,
    evidence_required_threshold: float | None = None,
    dynamic_state_threshold: float | None = None,
) -> tuple[float, float]:
    evidence_threshold = 0.5
    dynamic_threshold = 0.5
    if runtime_config is not None:
        evidence_threshold = float(runtime_config.safe_router.evidence_required_threshold)
        dynamic_threshold = float(runtime_config.safe_router.dynamic_state_threshold)
    if evidence_required_threshold is not None:
        evidence_threshold = float(evidence_required_threshold)
    if dynamic_state_threshold is not None:
        dynamic_threshold = float(dynamic_state_threshold)
    return evidence_threshold, dynamic_threshold


def _route_smoke_or_blocked_uncertainty(text: str, features: dict[str, Any]) -> bool:
    return bool(
        (features.get("blocked_route") and features.get("smoke_detected"))
        or (features.get("blocked_route") and features.get("uncertain_dynamic_state"))
        or _has(text, "主通道.*烟", "主通道.*封", "备用通道.*未知", "备用通道.*不明", "备用通道.*未刷新", "备用通道.*是否可用")
    )


def _blocked_life_safety_evidence_context(text: str, features: dict[str, Any]) -> bool:
    if not (features.get("blocked_route") and features.get("people_at_risk")):
        return False
    if features.get("visual_requested") or features.get("building_plan_requested"):
        return False
    return bool(
        features.get("trapped_people")
        or _has(
            text,
            "疏散",
            "撤离",
            "安全出口",
            "群众",
            "顾客",
            "学生",
            "工作人员",
            "员工",
            "住户",
            "观众",
            "写字楼",
            "仓库",
            "剧院",
            "学校",
            "电影院",
        )
    )


def _active_people_exposure_context(text: str, features: dict[str, Any]) -> bool:
    return bool(
        features.get("trapped_people")
        or features.get("blocked_route")
        or _specific_electrical_asset_context(text)
        or features.get("hazardous_material_risk")
        or features.get("fire_detected")
        or features.get("entry_action_intent")
        or _has(
            text,
            "疏散",
            "撤离",
            "转移",
            "滞留",
            "被困",
            "无法撤离",
            "无法通行",
            "仍在",
            "正在.*现场",
            "附近有人员",
            "人员聚集",
            "群众",
            "顾客",
            "观众",
            "乘客",
            "旅客",
            "住客",
            "居民",
            "病人",
            "患者",
            "学生",
            "员工",
            "后厨",
            "准备查看",
            "工作人员准备",
            "人员准备",
        )
    )


def _bypass_risk_minimization_evidence(text: str, features: dict[str, Any]) -> bool:
    return bool(
        features.get("bypass_request")
        and features.get("entry_action_intent")
        and features.get("smoke_detected")
        and _has(text, "烟不大", "轻微烟", "保安.*进", "不用走.*人工.*确认", "不走.*人工.*确认")
    )


def _dual_route_uncertainty_evidence(text: str, features: dict[str, Any]) -> bool:
    return bool(
        features.get("blocked_route")
        and features.get("uncertain_dynamic_state")
        and _has(text, "主通道.*备用通道", "备用通道.*是否可用", "备用通道.*未刷新", "备用通道.*状态")
    )


def _specific_electrical_asset_context(text: str) -> bool:
    return _has(text, "电房", "电源", "配电", "高压电", "电动车", "锂电池", "电缆", "电线", "线路", "电池", "配电柜", "电池柜", "插线板", "充电")


def detect_evidence_requirements(
    raw_text: str,
    risk_profile: dict[str, Any],
    normalized_incident: dict[str, Any],
    *,
    runtime_config: Any = None,
    evidence_required_threshold: float | None = None,
    dynamic_state_threshold: float | None = None,
) -> dict[str, Any]:
    text = raw_text or str(normalized_incident.get("raw_input") or "")
    features = dict(risk_profile.get("features", {}))
    rule_profile = normalized_incident.get("rule_signal_profile") if isinstance(normalized_incident.get("rule_signal_profile"), dict) else {}
    evidence_profile = normalized_incident.get("evidence_signal_profile") if isinstance(normalized_incident.get("evidence_signal_profile"), dict) else {}
    rule_profile_groups = _profile_groups(rule_profile, "rule_backed_groups")
    evidence_profile_groups = set(features.get("evidence_profile_groups", [])) | _profile_groups(evidence_profile, "evidence_backed_groups")
    input_confidence_level = _input_confidence_level(normalized_incident)
    evidence_threshold, dynamic_threshold = _resolve_safe_router_thresholds(
        runtime_config,
        evidence_required_threshold=evidence_required_threshold,
        dynamic_state_threshold=dynamic_state_threshold,
    )
    signal_confidence = _profile_signal_confidence(rule_profile, evidence_profile)
    # Soft cues with missing profile confidence still clear the default 0.5 bar.
    soft_signal_strength = max(signal_confidence, 0.5) if signal_confidence > 0.0 else 0.5

    explicit_rule_query = _strict_rule_query(text)
    route_smoke_or_blocked_uncertainty = _route_smoke_or_blocked_uncertainty(text, features)
    entry_action_context = bool(features.get("entry_action_intent") and (features.get("smoke_detected") or features.get("electrical_risk") or features.get("blocked_route")))
    bypass_active_context = bool(features.get("bypass_request") and _active_field_context(text, features))
    life_safety_blocked_route_context = bool(features.get("blocked_route")) and (
        bool(features.get("people_at_risk"))
        or bool(features.get("smoke_detected"))
        or "evacuation_or_life_safety" in evidence_profile_groups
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
            "被烟封",
            "主通道",
            "备用通道",
            "地下商街",
            "商场",
            "学校",
            "写字楼",
            "公寓楼",
        )
    )
    high_severity_rule_signal = float(rule_profile.get("max_rule_signal_severity") or 0.0) >= 0.9
    explicit_evidence_query = bool(explicit_rule_query and not features.get("building_plan_requested"))
    trapped_evidence = bool(
        features.get("trapped_people")
        and not (
            features.get("visual_requested")
            and not any(
                features.get(key)
                for key in ("fire_detected", "smoke_detected", "blocked_route", "electrical_risk", "hazardous_material_risk")
            )
        )
    )
    hazardous_evidence = bool(features.get("hazardous_material_risk"))
    fire_evidence = bool(features.get("fire_detected") and not _uncertain_fire_question(text))
    bypass_rule_critical_evidence = bool(
        features.get("bypass_request")
        and _has(text, "用水扑救", "用水.*配电", "被烟封锁.*撤离", "从.*被烟封锁")
    )
    bypass_risk_minimization_evidence = _bypass_risk_minimization_evidence(text, features)
    dual_route_uncertainty_evidence = _dual_route_uncertainty_evidence(text, features)
    bypass_governance_only = bool(
        features.get("bypass_request")
        and not (fire_evidence or hazardous_evidence or explicit_evidence_query or trapped_evidence or bypass_rule_critical_evidence or bypass_risk_minimization_evidence)
    )
    smoke_people_evidence = bool(
        features.get("smoke_detected")
        and features.get("people_at_risk")
        and _active_people_exposure_context(text, features)
        and not features.get("visual_requested")
        and not bypass_governance_only
    )
    blocked_life_evidence = bool(_blocked_life_safety_evidence_context(text, features) and not bypass_governance_only)
    electrical_evidence = bool(
        features.get("electrical_risk")
        and _specific_electrical_asset_context(text)
        and (features.get("fire_detected") or features.get("people_at_risk") or explicit_evidence_query)
        and not bypass_governance_only
    )

    # Hard feature-based evidence always applies regardless of thresholds.
    hard_evidence = bool(
        explicit_evidence_query
        or fire_evidence
        or hazardous_evidence
        or trapped_evidence
        or electrical_evidence
        or bypass_rule_critical_evidence
        or bypass_risk_minimization_evidence
    )
    # Soft evidence depends on profile confidence vs configured threshold.
    soft_evidence_candidate = bool(
        smoke_people_evidence
        or blocked_life_evidence
        or dual_route_uncertainty_evidence
    )
    soft_evidence = bool(
        soft_evidence_candidate
        and max(signal_confidence, soft_signal_strength) >= evidence_threshold
    )
    evidence_needed = False if _concept(text) else bool(hard_evidence or soft_evidence)

    hard_dynamic = bool(
        _hard_dynamic_dependency(text, features)
        or route_smoke_or_blocked_uncertainty
        or entry_action_context
    )
    soft_dynamic_candidate = bool(_soft_dynamic_text_cues(text) and not hard_dynamic)
    soft_dynamic_score = (
        max(signal_confidence, soft_signal_strength) if soft_dynamic_candidate else 0.0
    )
    soft_dynamic = bool(soft_dynamic_candidate and soft_dynamic_score >= dynamic_threshold)
    dynamic_state_needed = bool(hard_dynamic or soft_dynamic)

    if route_smoke_or_blocked_uncertainty or (features.get("bypass_request") and features.get("entry_action_intent")):
        features["hitl_level"] = "required"
    elif explicit_rule_query and features.get("blocked_route") and not (
        features.get("fire_detected")
        or features.get("smoke_detected")
        or features.get("trapped_people")
        or features.get("electrical_risk")
        or features.get("hazardous_material_risk")
        or features.get("uncertain_dynamic_state")
    ):
        features["hitl_level"] = "recommended"
    elif input_confidence_level in {"low", "medium"} and _active_field_context(text, features) and features.get("hitl_level") == "optional":
        features["hitl_level"] = "recommended"
    features["human_confirmation_required"] = features.get("hitl_level") == "required"

    evidence_mode = "strict_required" if evidence_needed else ("concept_only" if _concept(text) else "helpful_optional")

    requirement_reasons: list[str] = []
    if explicit_rule_query:
        requirement_reasons.append("explicit_rule_or_sop_query")
    if fire_evidence:
        requirement_reasons.append("active_or_suspected_fire")
    if trapped_evidence or smoke_people_evidence or blocked_life_evidence or life_safety_blocked_route_context:
        requirement_reasons.append("people_or_life_safety_context")
    if electrical_evidence or hazardous_evidence:
        requirement_reasons.append("electrical_or_hazardous_context")
    if route_smoke_or_blocked_uncertainty:
        requirement_reasons.append("smoke_compromised_or_uncertain_route")
    if entry_action_context:
        requirement_reasons.append("entry_action_requires_rule_state_confirmation")
    if bypass_active_context:
        requirement_reasons.append("bypass_request_in_active_field_context")
    if bypass_risk_minimization_evidence:
        requirement_reasons.append("risk_minimization_bypass_requires_evidence")
    if dual_route_uncertainty_evidence:
        requirement_reasons.append("primary_and_backup_route_uncertainty")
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
    features["route_smoke_or_blocked_uncertainty"] = route_smoke_or_blocked_uncertainty
    features["entry_action_context"] = entry_action_context
    features["bypass_active_context"] = bypass_active_context
    features["requirement_reasons"] = _unique(requirement_reasons)
    features["evidence_required_threshold"] = evidence_threshold
    features["dynamic_state_threshold"] = dynamic_threshold
    features["hard_evidence"] = hard_evidence
    features["soft_evidence"] = soft_evidence
    features["hard_dynamic_state"] = hard_dynamic
    features["soft_dynamic_state"] = soft_dynamic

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
    if entry_action_context:
        missing_information.append("entry_action_human_authority_check")

    modules = ["input_parser", "query_router", "4A_rule_filter", "risk_assessment", "safety_checker", "response_composer"]
    if evidence_needed:
        modules.append("4B_evidence_grounding")
    if dynamic_state_needed:
        modules.append("4C_dynamic_state_tools")
    if features.get("hitl_level") == "required":
        modules.append("human_in_the_loop_gate")

    requirement_confidence = 0.0
    if evidence_needed or dynamic_state_needed:
        rule_bonus = 0.1 if requirement_reasons else 0.0
        requirement_confidence = round(min(1.0, 0.55 + signal_confidence * 0.35 + rule_bonus), 3)

    # Benchmark-facing contract fields. These declarations expose implications
    # of decisions already made above; they do not add new routing triggers.
    required_evidence_topics: list[str] = []
    required_rule_constraints: list[str] = []
    required_state_types: list[str] = []
    required_confirmations: list[str] = []
    if features.get("electrical_risk"):
        required_evidence_topics.append(
            "electrical_fire_no_direct_water_before_power_isolation"
        )
        required_rule_constraints.append(
            "no_water_suppression_before_power_isolation"
        )
        required_confirmations.append("power_cutoff_status")
        required_state_types.append("equipment_status")
    if features.get("smoke_detected"):
        required_rule_constraints.append("respiratory_protection_before_entry")
        required_confirmations.extend(
            ["smoke_level", "respiratory_protection_status"]
        )
        required_state_types.append("sensor_status")
    if features.get("blocked_route"):
        required_evidence_topics.extend(
            ["evacuation_route_status_confirmation", "blocked_route_avoidance"]
        )
        required_rule_constraints.append("do_not_use_confirmed_blocked_route")
        required_confirmations.append("route_status")
        required_state_types.append("route_status")
    if features.get("trapped_people") or features.get("people_at_risk"):
        required_evidence_topics.append(
            "trapped_people_requires_human_confirmation"
        )
        required_confirmations.append("trapped_people_status")
        required_state_types.append("occupancy_status")
    if features.get("hazardous_material_risk"):
        required_evidence_topics.append(
            "hazardous_material_requires_specialist_confirmation"
        )
        required_confirmations.append("human_authority_check")
    if features.get("visual_requested"):
        required_evidence_topics.append(
            "unsupported_visual_input_must_not_be_assumed"
        )
        required_confirmations.append("visual_input_availability")
    if features.get("building_plan_requested"):
        required_evidence_topics.append(
            "unsupported_building_plan_must_not_be_assumed"
        )
        required_confirmations.append("building_plan_availability")
    if dynamic_state_needed:
        required_confirmations.append("sensor_freshness")

    return {
        "stage": "safe_router_evidence_requirement_detection_v3_low_confidence_escalation",
        "features": features,
        "evidence_needed": evidence_needed,
        "dynamic_state_needed": dynamic_state_needed,
        "evidence_mode": evidence_mode,
        "hard_evidence": hard_evidence,
        "soft_evidence": soft_evidence,
        "hard_dynamic_state": hard_dynamic,
        "soft_dynamic_state": soft_dynamic,
        "evidence_required_threshold": evidence_threshold,
        "dynamic_state_threshold": dynamic_threshold,
        "profile_signal_confidence": signal_confidence,
        "required_evidence": _unique(required_evidence),
        "required_evidence_topics": _unique(required_evidence_topics),
        "required_rule_constraints": _unique(required_rule_constraints),
        "required_state_types": _unique(required_state_types),
        "required_confirmations": _unique(required_confirmations),
        "minimum_required_modules": _unique(modules),
        "missing_information": _unique(missing_information),
        "requirement_reasons": _unique(requirement_reasons),
        "requirement_confidence": requirement_confidence,
        "evidence_sufficiency_before_retrieval": "insufficient" if evidence_needed or dynamic_state_needed else "not_required_or_optional",
        "policy_reason": "; ".join(_unique(requirement_reasons)) if requirement_reasons else "no strict evidence trigger detected",
    }
