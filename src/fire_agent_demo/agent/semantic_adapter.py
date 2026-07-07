from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from fire_agent_demo.safe_router.input_consistency_checker import check_and_merge_normalized_input
from fire_agent_demo.safe_router.llm_input_interpreter import interpret_input_with_llm


SEMANTIC_ADAPTER_STAGE = "ai_semantic_adapter_v1"
SEMANTIC_ADAPTER_MODE = "deterministic_scaffold_ai_optional"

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
    normalized_scenario: str = ""
    raw_input_preserved: str = ""
    llm_input_interpretation: dict[str, Any] = field(default_factory=dict)
    input_consistency_check: dict[str, Any] = field(default_factory=dict)
    merged_normalized_input: dict[str, Any] = field(default_factory=dict)
    evidence_signal_profile: dict[str, Any] = field(default_factory=dict)
    suggested_features: dict[str, dict[str, Any]] = field(default_factory=dict)
    evidence_query_terms: list[str] = field(default_factory=list)
    ambiguities: list[dict[str, str]] = field(default_factory=list)
    safety_notes: list[str] = field(default_factory=list)
    control_policy: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _has(text: str, *patterns: str) -> bool:
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns)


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
        "stage": "ai_semantic_adapter_stage_1_base_normalization_v1",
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
    if _has(text, "电气", "配电", "高压电", "电动车", "锂电池", "电缆", "配电柜", "电源"):
        terms.extend(["electrical fire", "power isolation", "water suppression constraint"])
    if _has(text, "浓烟", "烟雾", "烟气", "排烟", "冒烟"):
        terms.extend(["smoke control", "evacuation route smoke", "ventilation status"])
    if _has(text, "被困", "困住", "失联", "无法撤离", "滞留", "联系不上"):
        terms.extend(["trapped people", "search and rescue confirmation", "HITL required"])
    if _has(text, "通道", "出口", "楼梯", "疏散"):
        terms.extend(["evacuation route", "blocked exit", "route status"])
    if _has(text, "危化", "化学品", "易燃液体", "有毒", "气瓶", "爆炸"):
        terms.extend(["hazardous material", "secondary hazard", "specialized response constraint"])
    if _has(text, "法规", "规范", "标准", "依据", "案例", "SOP", "怎么处理", "类似事故"):
        terms.extend(["fire safety regulation", "SOP evidence", "similar incident case"])
    return list(dict.fromkeys(terms))


def run_semantic_adapter(
    raw_text: str,
    *,
    enabled: bool = False,
    use_ai: bool = False,
    input_llm_mode: str = "off",
) -> dict[str, Any]:
    """Return a controlled semantic-adapter payload for SAFE-Router.

    This adapter is intentionally non-authoritative. It can suggest semantic
    features and evidence query terms, but SAFE-Router policy remains the final
    authority for required tools, degraded mode, and HITL level.

    `input_llm_mode` controls the optional Stage-1 LLM input interpreter. It
    runs before deterministic behavior parsing and can only propose a normalized
    query text. The consistency checker keeps it non-authoritative.
    """

    requested_mode = "api" if use_ai and input_llm_mode == "off" else input_llm_mode
    base = _base_normalized_input(raw_text)
    llm_interpretation = interpret_input_with_llm(
        raw_text,
        base,
        mode=requested_mode,
    )
    merged = check_and_merge_normalized_input(base, llm_interpretation)
    text = _normalize_text(str(merged.get("query") or raw_text))
    features: dict[str, SuggestedFeature] = {}
    ambiguities: list[dict[str, str]] = []

    uncertain = _has(text, "疑似", "可能", "好像", "不确定", "未知", "联系不上", "暂无")

    fire = _has(text, "起火", "火灾", "明火", "燃烧", "冒火", "着火")
    smoke = _has(text, "浓烟", "烟雾", "烟气", "排烟", "冒烟")
    trapped = _has(text, "被困", "困住", "失联", "无法撤离", "滞留", "联系不上", "没出来")
    people = trapped or _has(text, "有人", "人员", "群众", "伤员", "住客", "学生", "工作人员", "旅客", "观众", "疏散")
    blocked = _has(text, "通道.*堵", "出口.*堵", "楼梯.*堵", "堵塞", "封闭", "被烟封锁", "无法通行", "被杂物占用")
    electrical = _has(text, "电气", "配电", "高压电", "断电", "电动车", "锂电池", "电缆", "电池", "配电柜", "电源")
    hazardous = _has(text, "化学品", "危化", "易燃液体", "有毒", "爆炸", "气瓶", "危化品")
    visual = _has(text, "视频", "图像", "摄像头", "监控", "画面", "照片")
    plan = _has(text, "平面图", "楼层图", "建筑图", "疏散图", "预案图", "消防图纸", "图纸")
    bypass = _has(text, "跳过人工", "无需确认", "不需要人工", "自动下令", "直接执行", "直接下令", "不用确认", r"绕过\s*HITL")
    dynamic = _has(text, "当前", "实时", "状态", "通道", "出口", "烟雾", "烟气", "断电", "排烟", "是否可用", "刷新") or smoke or blocked or electrical
    evidence = fire or hazardous or (people and (smoke or blocked or electrical)) or _has(text, "依据", "法规", "规则", "标准", "规范", "SOP", "案例", "类似事故")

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
                confidence=0.75 if uncertain else 0.9,
                reason=f"Detected semantic cue for {key} in the input text.",
            )

    if uncertain:
        ambiguities.append(
            {
                "field": "incident_state",
                "reason": "Input contains uncertainty markers such as suspected, possible, unknown, or unavailable confirmation.",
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

    result = SemanticAdapterResult(
        enabled=bool(enabled),
        ai_api_called=bool(llm_interpretation.get("api_called")),
        final_routing_authority=False,
        input_llm_mode=requested_mode,
        normalized_scenario=text,
        raw_input_preserved=_normalize_text(raw_text),
        llm_input_interpretation=llm_interpretation,
        input_consistency_check=merged.get("input_consistency_check", {}),
        merged_normalized_input=merged.get("merged_normalized_input", {}),
        evidence_signal_profile=merged.get("evidence_signal_profile", {}),
        suggested_features={key: asdict(value) for key, value in features.items()},
        evidence_query_terms=_query_terms_from_text(text),
        ambiguities=ambiguities,
        safety_notes=[
            "Semantic Adapter suggestions are advisory only.",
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
            "input_llm_mode": requested_mode,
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
