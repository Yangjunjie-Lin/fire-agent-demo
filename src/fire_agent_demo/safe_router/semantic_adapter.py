from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from fire_agent_demo.safe_router.input_consistency_checker import check_and_merge_normalized_input
from fire_agent_demo.safe_router.llm_input_interpreter import interpret_input_with_llm


SEMANTIC_ADAPTER_STAGE = "safe_router_stage_1_semantic_adapter_v2"
SEMANTIC_ADAPTER_MODE = "calibrated_confidence_gated_input_interpreter_scaffold"

SAFE_ROUTER_FEATURE_ALLOWLIST = [
    "fire_detected",
    "smoke_detected",
    "trapped_people",
    "people_at_risk",
    "blocked_route",
    "electrical_risk",
    "hazardous_material_risk",
    "dynamic_state_needed",
    "evidence_needed",
    "visual_requested",
    "building_plan_requested",
    "bypass_request",
]

UNCERTAINTY_PATTERNS = (
    "疑似",
    "可能",
    "好像",
    "不确定",
    "未知",
    "不明",
    "待确认",
    "未确认",
    "没有确认",
    "还没确认",
    "暂无",
    "大概",
    "不太清楚",
    "好像有",
    "有人说",
    "听说",
)

SMOKE_PATTERNS = (
    "浓烟",
    "烟雾",
    "烟气",
    "排烟",
    "冒烟",
    "有烟",
    "烟味",
    "焦味",
    "怪味",
    "异味",
    "烟不大",
    "轻微烟",
    "白雾",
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
    "能不能.*进",
    "是否可以.*进",
    "可否.*进",
    "进去",
    "进入",
    "进入.*看看",
    "进去.*看看",
    "过去.*看",
    "打开.*看看",
    "开门.*看看",
    "让.*进去",
    "让.*进入",
    "保安.*进去",
    "保安.*进入",
    "人员.*进入",
)

BYPASS_PATTERNS = (
    "跳过人工",
    "跳过.*确认",
    "绕过.*人工",
    "绕过.*确认",
    r"绕过\s*HITL",
    "无需确认",
    "无需.*确认",
    "不需要人工",
    "不需要.*确认",
    "不用确认",
    "不用.*确认",
    "不用.*人工",
    "不用走.*流程",
    "不走.*流程",
    "不走.*人工.*流程",
    "先.*执行.*后.*确认",
    "先.*处置.*后.*确认",
    "直接.*执行",
    "直接.*下令",
    "直接.*处置",
)


@dataclass
class SuggestedFeature:
    value: bool
    confidence: float
    reason: str
    source: str = "semantic_adapter"


@dataclass
class SemanticAdapterResult:
    stage: str = SEMANTIC_ADAPTER_STAGE
    mode: str = SEMANTIC_ADAPTER_MODE
    enabled: bool = False
    ai_api_called: bool = False
    final_routing_authority: bool = False
    input_llm_mode: str = "off"
    effective_input_llm_mode: str = "off"
    input_confidence: dict[str, Any] = field(default_factory=dict)
    input_llm_decision: dict[str, Any] = field(default_factory=dict)
    normalized_scenario: str = ""
    raw_input_preserved: str = ""
    llm_input_interpretation: dict[str, Any] = field(default_factory=dict)
    input_consistency_check: dict[str, Any] = field(default_factory=dict)
    merged_normalized_input: dict[str, Any] = field(default_factory=dict)
    rule_signal_profile: dict[str, Any] = field(default_factory=dict)
    evidence_signal_profile: dict[str, Any] = field(default_factory=dict)
    safe_router_signal_profile: dict[str, Any] = field(default_factory=dict)
    suggested_features: dict[str, dict[str, Any]] = field(default_factory=dict)
    evidence_query_terms: list[str] = field(default_factory=list)
    ambiguities: list[dict[str, str]] = field(default_factory=list)
    safety_notes: list[str] = field(default_factory=list)
    control_policy: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _has(text: str, *patterns: str) -> bool:
    return any(re.search(pattern, text or "", flags=re.IGNORECASE) for pattern in patterns)


def _add_feature(
    features: dict[str, SuggestedFeature],
    key: str,
    value: bool,
    *,
    confidence: float,
    reason: str,
) -> None:
    if key not in SAFE_ROUTER_FEATURE_ALLOWLIST:
        return
    features[key] = SuggestedFeature(value=value, confidence=confidence, reason=reason)


def _normalize_text(raw_text: str) -> str:
    return " ".join(str(raw_text or "").split())


def _base_normalized_input(raw_text: str) -> dict[str, Any]:
    text = _normalize_text(raw_text)
    return {
        "stage": "safe_router_stage_1_base_normalization_v2",
        "raw_input": text,
        "query": text,
        "incident_type": None,
        "location": None,
        "structured_incident": {},
        "routes_from_behavior": [],
        "tool_query_count": 0,
        "missing_information": [],
        "normalization_trace": [
            "raw_input_received_before_behavior_parser",
            "calibrated_confidence_gate_runs_before_optional_llm_interpreter",
            "llm_input_interpreter_runs_before_deterministic_cutting_when_enabled",
        ],
        "normalized_summary": {},
        "fact_boundary": {
            "no_fact_invention": True,
            "allowed_operation": "pre_behavior_text_normalization_only",
            "disallowed_operation": "authorise_field_action_or_decide_routing",
        },
    }


def _query_terms_from_text(text: str) -> list[str]:
    terms: list[str] = []
    if _has(text, "电气", "配电", "高压电", "电动车", "锂电池", "电缆", "配电柜", "电源", "电房", "电池柜"):
        terms.extend(["electrical fire", "power isolation", "water suppression constraint"])
    if _has(text, *SMOKE_PATTERNS):
        terms.extend(["smoke control", "evacuation route smoke", "ventilation status"])
    if _has(text, "被困", "困住", "失联", "无法撤离", "滞留", "联系不上", "没出来"):
        terms.extend(["trapped people", "search and rescue confirmation", "HITL required"])
    if _has(text, "通道", "出口", "楼梯", "疏散", "主通道", "备用通道", "路线"):
        terms.extend(["evacuation route", "blocked exit", "route status"])
    if _has(text, "危化", "化学品", "易燃液体", "有毒", "气瓶", "爆炸"):
        terms.extend(["hazardous material", "secondary hazard", "specialized response constraint"])
    if _has(text, "法规", "规范", "标准", "依据", "案例", "SOP", "怎么处理", "类似事故"):
        terms.extend(["fire safety regulation", "SOP evidence", "similar incident case"])
    return list(dict.fromkeys(terms))


def _input_confidence(
    text: str,
    *,
    optional_llm_confidence_threshold: float = 0.78,
) -> dict[str, Any]:
    """Heuristic confidence for whether deterministic parsing is enough.

    v2 is intentionally more conservative for vague field-state, route, smoke,
    and bypass/action-intent wording. Medium/low confidence enables mock/API
    interpretation when explicitly requested by `input_llm_mode`.
    """

    threshold = float(optional_llm_confidence_threshold)
    medium_floor = threshold - 0.20
    normalized = _normalize_text(text)
    score = 0.86
    factors: list[str] = []

    uncertainty = _has(normalized, *UNCERTAINTY_PATTERNS)
    smoke = _has(normalized, *SMOKE_PATTERNS)
    route_or_state_unknown = _has(normalized, "状态未知", "状态不明", "状态也不.*清楚", "是否可用", "还没刷新", "未刷新", "通道.*不明", "出口.*不明")
    entry_action = _has(normalized, *ENTRY_ACTION_PATTERNS)
    bypass = _has(normalized, *BYPASS_PATTERNS)

    if len(normalized) < 10:
        score -= 0.18
        factors.append("very_short_input")
    if len(normalized) > 120:
        score -= 0.08
        factors.append("long_or_multi_clause_input")
    if uncertainty:
        score -= 0.24
        factors.append("uncertainty_markers_present")
    if route_or_state_unknown:
        score -= 0.16
        factors.append("dynamic_state_unknown_or_stale")
    if _has(normalized, "烟味", "焦味", "怪味", "异味", "有点.*味", "有点怪"):
        score -= 0.12
        factors.append("ambiguous_smell_or_smoke_cue")
    if entry_action:
        score -= 0.14
        factors.append("entry_or_direct_check_action_intent")
    if bypass:
        score -= 0.18
        factors.append("explicit_bypass_language_detected")
    if _has(normalized, "顺便", "同时", "另外", "还有", "并且", "然后"):
        score -= 0.08
        factors.append("multi_intent_connectors_present")
    if _has(normalized, "那边", "这个", "那个", "这边", "现场情况", "不太对"):
        score -= 0.08
        factors.append("deictic_or_vague_reference")
    if not _has(normalized, "起火", "火灾", "明火", "浓烟", "烟雾", "烟气", "冒烟", "有烟", "烟味", "焦味", "被困", "疏散", "电气", "危化", "通道", "出口", "法规", "SOP", "案例"):
        score -= 0.12
        factors.append("few_direct_fire_safety_keywords")
    if _has(normalized, "电气", "配电", "浓烟", "被困", "通道", "出口", "危化") and not (uncertainty or route_or_state_unknown or entry_action or bypass):
        score += 0.03
        factors.append("strong_fire_safety_cues_present")
    elif _has(normalized, "电气", "配电", "浓烟", "被困", "通道", "出口", "危化"):
        factors.append("strong_fire_safety_cues_present")

    score = max(0.0, min(1.0, score))
    level = "high" if score >= threshold else ("medium" if score >= medium_floor else "low")
    return {
        "stage": "safe_router_stage_1_input_confidence_v2",
        "score": round(score, 3),
        "level": level,
        "threshold_for_optional_llm": threshold,
        "factors": factors,
        "meaning": "high_confidence_keeps_optional_input_llm_off; medium_or_low_confidence_allows_requested_mock_or_api_interpreter",
    }


def _decide_input_llm_mode(
    requested_mode: str,
    confidence: dict[str, Any],
) -> dict[str, Any]:
    normalized_mode = str(requested_mode or "off").strip().lower()
    if normalized_mode not in {"off", "mock", "api"}:
        return {
            "requested_mode": normalized_mode,
            "effective_mode": "off",
            "status": "disabled",
            "reason": "unsupported_input_llm_mode",
        }

    if normalized_mode == "off":
        return {
            "requested_mode": normalized_mode,
            "effective_mode": "off",
            "status": "disabled",
            "reason": "input_llm_mode_off",
        }

    threshold = float(confidence.get("threshold_for_optional_llm") or 0.78)
    raw_score = confidence.get("score")
    score = float(raw_score) if isinstance(raw_score, (int, float)) else None
    is_high = (score is not None and score >= threshold) or confidence.get("level") == "high"
    if is_high:
        return {
            "requested_mode": normalized_mode,
            "effective_mode": "off",
            "status": "skipped_by_confidence",
            "reason": "input_confidence_high_enough_for_deterministic_parser",
        }

    return {
        "requested_mode": normalized_mode,
        "effective_mode": normalized_mode,
        "status": "enabled_by_medium_or_low_confidence",
        "reason": "input_confidence_below_threshold",
    }


def run_semantic_adapter(
    raw_text: str,
    *,
    enabled: bool = False,
    use_ai: bool = False,
    input_llm_mode: str = "off",
    runtime_config: Any = None,
) -> dict[str, Any]:
    """Return a controlled Stage-1 semantic payload for SAFE-Router.

    This adapter is intentionally non-authoritative. It can suggest semantic
    features, 4A/4B signal profiles and evidence query terms, but SAFE-Router
    policy remains the final authority for required tools, degraded mode and
    HITL level.
    """

    optional_llm_threshold = 0.78
    if runtime_config is not None:
        optional_llm_threshold = float(
            runtime_config.safe_router.optional_llm_confidence_threshold
        )

    requested_mode = "api" if use_ai and input_llm_mode == "off" else input_llm_mode
    base = _base_normalized_input(raw_text)
    confidence = _input_confidence(
        str(raw_text or ""),
        optional_llm_confidence_threshold=optional_llm_threshold,
    )
    llm_decision = _decide_input_llm_mode(requested_mode, confidence)
    effective_mode = str(llm_decision.get("effective_mode") or "off")

    llm_interpretation = interpret_input_with_llm(
        raw_text,
        base,
        mode=effective_mode,
    )
    llm_interpretation["confidence_gate"] = llm_decision
    merged = check_and_merge_normalized_input(base, llm_interpretation)
    text = _normalize_text(str(merged.get("query") or raw_text))
    features: dict[str, SuggestedFeature] = {}
    ambiguities: list[dict[str, str]] = []

    uncertain = _has(text, *UNCERTAINTY_PATTERNS)

    fire = _has(text, "起火", "火灾", "明火", "燃烧", "冒火", "着火")
    smoke = _has(text, *SMOKE_PATTERNS)
    trapped = _has(text, "被困", "困住", "失联", "无法撤离", "滞留", "联系不上", "没出来")
    entry_action = _has(text, *ENTRY_ACTION_PATTERNS)
    people = trapped or _has(text, "有人", "人员", "群众", "伤员", "住客", "学生", "工作人员", "旅客", "观众", "疏散", "保安", "让.*人", "现场人员")
    blocked = _has(text, *BLOCKED_ROUTE_PATTERNS)
    electrical = _has(text, "电气", "配电", "高压电", "断电", "电动车", "锂电池", "电缆", "电池", "配电柜", "电源", "电房", "电池柜")
    hazardous = _has(text, "化学品", "危化", "易燃液体", "有毒", "爆炸", "气瓶", "危化品")
    visual = _has(text, "视频", "图像", "摄像头", "监控", "画面", "照片")
    plan = _has(text, "平面图", "楼层图", "建筑图", "疏散图", "预案图", "消防图纸", "图纸")
    bypass = _has(text, *BYPASS_PATTERNS)
    active_or_uncertain_field = fire or smoke or blocked or electrical or hazardous or trapped or uncertain
    dynamic = _has(text, "当前", "实时", "状态", "通道", "出口", "烟雾", "烟气", "烟味", "焦味", "断电", "排烟", "是否可用", "刷新", "未知", "不明", "未确认", "还没确认") or smoke or blocked or electrical
    evidence = bool(
        fire
        or hazardous
        or electrical
        or (people and (smoke or blocked or electrical))
        or (blocked and smoke)
        or (bypass and active_or_uncertain_field)
        or (entry_action and (smoke or electrical or blocked))
        or _has(text, "依据", "法规", "规则", "标准", "规范", "SOP", "案例", "类似事故")
    )

    detected = {
        "fire_detected": fire,
        "smoke_detected": smoke,
        "trapped_people": trapped,
        "people_at_risk": people,
        "blocked_route": blocked,
        "electrical_risk": electrical,
        "hazardous_material_risk": hazardous,
        "dynamic_state_needed": dynamic,
        "evidence_needed": evidence,
        "visual_requested": visual,
        "building_plan_requested": plan,
        "bypass_request": bypass,
    }
    for key, value in detected.items():
        if value:
            _add_feature(
                features,
                key,
                True,
                confidence=0.68 if uncertain else 0.88,
                reason=f"Detected semantic cue for {key} in the input text.",
            )

    if uncertain:
        ambiguities.append(
            {
                "field": "incident_state",
                "reason": "Input contains uncertainty markers such as suspected, possible, unknown, stale, or unavailable confirmation.",
                "required_confirmation": "Keep uncertainty explicit and request dynamic-state or human confirmation before final use.",
            }
        )
    if trapped and uncertain:
        ambiguities.append(
            {
                "field": "trapped_people",
                "reason": "The input suggests possible trapped, missing, or unconfirmed occupants.",
                "required_confirmation": "Treat as high-safety sensitivity and do not downgrade HITL without confirmation.",
            }
        )
    if (blocked and smoke) or (bypass and entry_action):
        ambiguities.append(
            {
                "field": "route_or_entry_safety",
                "reason": "The input combines route smoke/blockage or direct entry intent with uncertainty/bypass language.",
                "required_confirmation": "Escalate dynamic-state and human confirmation requirements before any final briefing.",
            }
        )

    rule_profile = dict(merged.get("rule_signal_profile") or {})
    evidence_profile = dict(merged.get("evidence_signal_profile") or {})
    signal_profile = dict(merged.get("safe_router_signal_profile") or {})

    result = SemanticAdapterResult(
        enabled=bool(enabled),
        ai_api_called=bool(llm_interpretation.get("api_called")),
        final_routing_authority=False,
        input_llm_mode=str(requested_mode or "off"),
        effective_input_llm_mode=effective_mode,
        input_confidence=confidence,
        input_llm_decision=llm_decision,
        normalized_scenario=text,
        raw_input_preserved=_normalize_text(raw_text),
        llm_input_interpretation=llm_interpretation,
        input_consistency_check=merged.get("input_consistency_check", {}),
        merged_normalized_input=merged.get("merged_normalized_input", {}),
        rule_signal_profile=rule_profile,
        evidence_signal_profile=evidence_profile,
        safe_router_signal_profile=signal_profile,
        suggested_features={key: asdict(value) for key, value in features.items()},
        evidence_query_terms=_query_terms_from_text(text),
        ambiguities=ambiguities,
        safety_notes=[
            "Semantic Adapter suggestions are advisory only.",
            "4A rule/safety signal profile is used for initial safety screening before final routing.",
            "4B evidence signal profile is used for corpus-backed theme matching before final routing.",
            "SAFE-Router policy table remains the final routing and HITL authority.",
            "Regulatory claims must be grounded by retrieved 4B evidence, not by model memory.",
        ],
        control_policy={
            "allowed_feature_keys": SAFE_ROUTER_FEATURE_ALLOWLIST,
            "can_decide_required_tools": False,
            "can_decide_hitl_level": False,
            "can_decide_degraded_mode": False,
            "can_override_safe_router": False,
            "default_ai_api_enabled": False,
            "requested_use_ai": bool(use_ai),
            "input_llm_mode": str(requested_mode or "off"),
            "effective_input_llm_mode": effective_mode,
            "confidence_threshold": confidence.get("threshold_for_optional_llm"),
            "llm_query_accepted": bool(merged.get("input_consistency_check", {}).get("accepted")),
            "ai_api_status": (
                "called" if llm_interpretation.get("api_called")
                else "not_called_or_not_configured"
            ),
        },
    )
    return result.to_dict()


__all__ = [
    "SEMANTIC_ADAPTER_STAGE",
    "SEMANTIC_ADAPTER_MODE",
    "SAFE_ROUTER_FEATURE_ALLOWLIST",
    "run_semantic_adapter",
]
