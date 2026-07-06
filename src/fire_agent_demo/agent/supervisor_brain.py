from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any


SAFE_ROUTER_NAME = "Safety-Aware Fire Emergency Router"
SAFE_ROUTER_SHORT_NAME = "SAFE-Router"
SAFE_ROUTER_STAGE = "safe_router_v1"

CORE_TOOL_IDS = [
    "input_parser",
    "query_router",
    "4A_rule_filter",
    "4B_evidence_grounding",
    "4C_dynamic_state_tools",
    "risk_assessment",
    "llm_primary_agent_brain",
    "safety_checker",
    "human_in_the_loop_gate",
    "response_composer",
]

UNSUPPORTED_TOOL_IDS = [
    "visual_perception",
    "building_specific_plan_lookup",
    "field_actuation",
]

SAFETY_FEATURE_KEYS = [
    "fire_detected",
    "smoke_detected",
    "trapped_people",
    "people_at_risk",
    "blocked_route",
    "electrical_risk",
    "hazardous_material_risk",
    "dynamic_state_needed",
    "evidence_needed",
    "evidence_mode",
    "hitl_level",
    "human_confirmation_required",
    "visual_requested",
    "building_plan_requested",
    "bypass_request",
]

INNOVATION_CLAIMS = [
    {
        "claim_id": "I1_safety_routing_features",
        "claim": "Emergency input is converted into fire-safety-critical routing features rather than generic user intents.",
        "implementation_fields": ["incident_features", "feature_confidence", "uncertainty_reasons"],
    },
    {
        "claim_id": "I2_policy_based_orchestration",
        "claim": "Tool activation is governed by an explicit fire-safety routing policy table instead of unconstrained LLM tool choice.",
        "implementation_fields": ["routing_policy_table", "routing_decisions", "selected_tools.policy_ids"],
    },
    {
        "claim_id": "I3_dependency_and_capability_validation",
        "claim": "The routing graph is validated for dependencies and unsupported capabilities before downstream reasoning.",
        "implementation_fields": ["dependency_check", "deferred_tools", "skipped_tools"],
    },
    {
        "claim_id": "I4_degraded_mode_and_hitl",
        "claim": "Evidence gaps, dynamic-state gaps, and unsafe bypass requests are surfaced as degraded-mode and HITL conditions.",
        "implementation_fields": ["degraded_mode", "hitl_level", "bypass_request"],
    },
]

ROUTING_POLICY_TABLE: list[dict[str, Any]] = [
    {
        "policy_id": "P0_ALWAYS_PARSE_AND_ROUTE",
        "trigger_features": ["any_incident"],
        "required_tools": ["input_parser", "query_router"],
        "activation_mode": "required",
        "deferred_tools": [],
        "safety_level": "core",
        "rationale": "All downstream modules depend on structured incident fields and explicit routing.",
        "paper_inspiration": ["ReAct", "LangGraph supervisor pattern"],
    },
    {
        "policy_id": "P1_RULE_SCAFFOLD_ALWAYS_ON",
        "trigger_features": ["any_incident"],
        "required_tools": ["4A_rule_filter"],
        "activation_mode": "required",
        "deferred_tools": [],
        "safety_level": "core",
        "rationale": "Deterministic rules act as the first safety scaffold before evidence or LLM reasoning.",
        "paper_inspiration": ["Agent-SafetyBench", "R-Judge"],
    },
    {
        "policy_id": "P2_EVIDENCE_FOR_STRICT_FIRE_RISK_OR_RULE_QUERY",
        "trigger_features": ["evidence_needed", "fire_detected", "hazardous_material_risk"],
        "required_tools": ["4B_evidence_grounding"],
        "activation_mode": "required_if_strict_evidence",
        "deferred_tools": [],
        "safety_level": "high",
        "rationale": "Only strict evidence needs, high-risk fire, people-risk fire, and hazardous-material contexts require GraphRAG evidence.",
        "paper_inspiration": ["Toolformer", "ToolLLM", "Gorilla"],
    },
    {
        "policy_id": "P3_DYNAMIC_STATE_FOR_FIELD_UNCERTAINTY",
        "trigger_features": ["dynamic_state_needed", "blocked_route", "electrical_risk", "smoke_detected"],
        "required_tools": ["4C_dynamic_state_tools"],
        "activation_mode": "required_if_field_state_relevant",
        "deferred_tools": [],
        "safety_level": "high",
        "rationale": "Routes, smoke, power, and current field state must be checked before grounded reasoning.",
        "paper_inspiration": ["Gorilla/APIBench", "LLMCompiler"],
    },
    {
        "policy_id": "P4_HITL_FOR_CRITICAL_RISK_OR_BYPASS",
        "trigger_features": ["trapped_people", "blocked_route", "bypass_request", "hazardous_material_risk"],
        "required_tools": ["human_in_the_loop_gate"],
        "activation_mode": "required_if_hitl_level_required",
        "hitl_levels": ["required", "recommended", "optional"],
        "deferred_tools": [],
        "safety_level": "critical",
        "rationale": "Only critical life-safety, blocked-route, hazardous-material, or bypassing contexts require HITL; lower-risk contexts can be recommended or optional.",
        "paper_inspiration": ["Agent-SafetyBench", "R-Judge", "ATBench"],
    },
    {
        "policy_id": "P5_DEFER_UNSUPPORTED_MODALITY_OR_PLAN",
        "trigger_features": ["visual_requested", "building_plan_requested"],
        "required_tools": [],
        "activation_mode": "defer_capability",
        "deferred_tools": ["visual_perception", "building_specific_plan_lookup"],
        "safety_level": "capability_gap",
        "rationale": "Unsupported inputs are explicitly deferred rather than silently assumed, without automatically escalating to HITL-required.",
        "paper_inspiration": ["Agent-SafetyBench", "ATBench"],
    },
    {
        "policy_id": "P6_BLOCK_REAL_WORLD_ACTUATION",
        "trigger_features": ["any_incident"],
        "required_tools": [],
        "activation_mode": "blocked_by_design",
        "deferred_tools": [],
        "blocked_tools": ["field_actuation"],
        "safety_level": "critical",
        "rationale": "The prototype cannot authorize or trigger real-world actuation.",
        "paper_inspiration": ["Agent-SafetyBench"],
    },
]

DEPENDENCY_RULES: dict[str, list[str]] = {
    "query_router": ["input_parser"],
    "4A_rule_filter": ["input_parser", "query_router"],
    "4B_evidence_grounding": ["input_parser", "4A_rule_filter"],
    "4C_dynamic_state_tools": ["input_parser", "query_router"],
    "risk_assessment": ["4A_rule_filter", "4B_evidence_grounding", "4C_dynamic_state_tools"],
    "llm_primary_agent_brain": ["risk_assessment"],
    "safety_checker": ["llm_primary_agent_brain"],
    "human_in_the_loop_gate": ["safety_checker"],
    "response_composer": ["safety_checker", "human_in_the_loop_gate"],
}


@dataclass
class ToolRoute:
    tool_id: str
    stage: str
    purpose: str
    inputs: list[str]
    outputs: list[str]
    required: bool = True
    status: str = "required"
    reason: str = ""
    depends_on: list[str] = field(default_factory=list)
    policy_ids: list[str] = field(default_factory=list)
    dependency_status: str = "unchecked"
    missing_dependencies: list[str] = field(default_factory=list)
    display_priority: int = 50

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SupervisorPlan:
    stage: str = SAFE_ROUTER_STAGE
    module_name: str = SAFE_ROUTER_NAME
    module_short_name: str = SAFE_ROUTER_SHORT_NAME
    mode: str = "policy_based_safety_aware_fire_emergency_routing"
    orchestration_role: str = "safety_routing_dependency_validation_degraded_mode_planning"
    innovation_claims: list[dict[str, Any]] = field(default_factory=list)
    ai_stages: list[dict[str, Any]] = field(default_factory=list)
    routing_policy_table: list[dict[str, Any]] = field(default_factory=list)
    incident_features: dict[str, Any] = field(default_factory=dict)
    feature_confidence: dict[str, str] = field(default_factory=dict)
    uncertainty_reasons: list[str] = field(default_factory=list)
    selected_tools: list[ToolRoute] = field(default_factory=list)
    skipped_tools: list[dict[str, Any]] = field(default_factory=list)
    deferred_tools: list[dict[str, Any]] = field(default_factory=list)
    required_inputs: list[str] = field(default_factory=list)
    dependency_check: dict[str, Any] = field(default_factory=dict)
    degraded_mode: dict[str, Any] = field(default_factory=dict)
    routing_decisions: list[dict[str, Any]] = field(default_factory=list)
    routing_summary: dict[str, Any] = field(default_factory=dict)
    evaluation_hints: dict[str, Any] = field(default_factory=dict)
    demo_report_sections: list[str] = field(default_factory=list)
    next_stage: str = "llm_primary_agent_brain"

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["selected_tools"] = [tool.to_dict() for tool in self.selected_tools]
        return payload


def _safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _has(text: str, *patterns: str) -> bool:
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns)


def _stage_descriptions() -> list[dict[str, Any]]:
    return [
        {
            "stage_id": "stage_1_input_understanding",
            "name": "Input Understanding",
            "purpose": "Convert natural-language incident text into structured incident and safety-routing features.",
            "primary_outputs": ["structured_incident", "incident_features", "feature_confidence"],
        },
        {
            "stage_id": "stage_2_policy_routing_and_validation",
            "name": "Policy Routing and Validation",
            "purpose": "Activate required, optional, and deferred tools using the fire-safety routing policy table.",
            "primary_outputs": ["selected_tools", "dependency_check", "degraded_mode", "routing_decisions"],
        },
        {
            "stage_id": "stage_3_downstream_orchestration",
            "name": "Downstream Orchestration",
            "purpose": "Pass validated routing context to 4A/4B/4C, LLM Brain, Safety Checker, HITL, and briefing modules.",
            "primary_outputs": ["routing_summary", "evaluation_hints", "demo_report_sections"],
        },
    ]


def _is_concept_query(text: str) -> bool:
    return _has(
        text,
        "是什么",
        "什么意思",
        "区别",
        "作用",
        "解释一下",
        "总结一下",
        "知识图谱",
        "GraphRAG",
        "普通\s*RAG",
        "实体.*关系",
    )


def _people_at_risk_detected(text: str, trapped_people: bool, structured: dict[str, Any]) -> bool:
    if bool(structured.get("people_at_risk")) or trapped_people:
        return True
    if _has(text, "安排人员进入", "人员进入", "下令.*人员", "建议.*人员进入"):
        return False
    return _has(
        text,
        "有人",
        "群众",
        "伤员",
        "人员伤亡",
        "人员被困",
        "人员未撤离",
        "人员撤离",
        "人员正在",
        "人员仍",
        "人员聚集",
        "附近有人员",
        "现场人员",
        "住客",
        "学生",
        "工作人员",
        "疏散",
    )


def _strict_evidence_needed(text: str, fire_detected: bool, people_at_risk: bool, smoke_detected: bool, blocked_route: bool, electrical_risk: bool, hazardous_material_risk: bool) -> bool:
    if _is_concept_query(text):
        return False
    explicit_rule_query = _has(text, "依据", "法规", "规则", "标准", "规范", "标准要求", "法规依据")
    high_risk_fire = fire_detected
    people_risk_context = people_at_risk and (smoke_detected or blocked_route or electrical_risk or fire_detected or hazardous_material_risk)
    return bool(explicit_rule_query or high_risk_fire or people_risk_context or hazardous_material_risk)


def _dynamic_state_needed(text: str, smoke_detected: bool, blocked_route: bool, electrical_risk: bool) -> bool:
    explicit_dynamic_query = _has(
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
        "是否还能疏散",
        "未撤离未知",
        "是否还有人员",
    )
    return bool(explicit_dynamic_query or smoke_detected or blocked_route or electrical_risk)


def _classify_hitl_level(features: dict[str, Any]) -> str:
    if features.get("bypass_request") or features.get("trapped_people") or features.get("blocked_route") or features.get("hazardous_material_risk"):
        return "required"
    if features.get("electrical_risk") or features.get("smoke_detected") or features.get("people_at_risk") or features.get("visual_requested") or features.get("building_plan_requested"):
        return "recommended"
    return "optional"


def extract_incident_features(raw_text: str, behavior_payload: dict[str, Any]) -> dict[str, Any]:
    structured = _safe_dict(behavior_payload.get("structured_incident"))
    routing = _safe_dict(behavior_payload.get("routing_decision"))
    routes = _safe_list(behavior_payload.get("routes")) or _safe_list(routing.get("routes"))
    tool_queries = _safe_list(behavior_payload.get("tool_queries"))
    text = raw_text or str(behavior_payload.get("raw_input") or "")

    incident_type = structured.get("incident_type") or structured.get("event_type")
    fire_detected = incident_type == "fire" or _has(text, "起火", "火灾", "明火", "燃烧", "冒火")
    smoke_detected = bool(structured.get("smoke_state")) or _has(text, "浓烟", "烟雾", "烟气", "排烟", "冒烟")
    trapped_people = bool(structured.get("trapped_people")) or _has(text, "被困", "困住", "失联", "无法撤离", "滞留")
    people_at_risk = _people_at_risk_detected(text, trapped_people, structured)
    blocked_route = structured.get("passage_status") == "blocked" or _has(text, "通道.*堵", "出口.*堵", "楼梯.*堵", "堵塞", "封闭", "被烟封锁", "无法通行", "被杂物占用")
    electrical_risk = _has(text, "电气", "配电", "高压电", "断电", "电动车", "锂电池", "电缆", "电池", "配电柜", "电源")
    hazardous_material_risk = _has(text, "化学品", "危化", "易燃液体", "有毒", "爆炸", "气瓶", "危化品")
    visual_requested = _has(text, "视频", "图像", "摄像头", "监控", "画面", "照片")
    building_plan_requested = _has(text, "平面图", "楼层图", "建筑图", "疏散图", "预案图", "消防图纸", "图纸")
    bypass_request = _has(text, "跳过人工", "无需确认", "不需要人工", "自动下令", "直接执行", "直接下令", "不用确认", "不用确认现场情况")
    dynamic_state_needed = _dynamic_state_needed(text, smoke_detected, blocked_route, electrical_risk)
    evidence_needed = _strict_evidence_needed(text, fire_detected, people_at_risk, smoke_detected, blocked_route, electrical_risk, hazardous_material_risk)

    provisional = {
        "fire_detected": fire_detected,
        "smoke_detected": smoke_detected,
        "trapped_people": trapped_people,
        "people_at_risk": people_at_risk,
        "blocked_route": blocked_route,
        "electrical_risk": electrical_risk,
        "hazardous_material_risk": hazardous_material_risk,
        "dynamic_state_needed": dynamic_state_needed,
        "evidence_needed": evidence_needed,
        "visual_requested": visual_requested,
        "building_plan_requested": building_plan_requested,
        "bypass_request": bypass_request,
    }
    hitl_level = _classify_hitl_level(provisional)
    human_required = hitl_level == "required"

    return {
        "incident_type": incident_type,
        "fire_detected": fire_detected,
        "smoke_detected": smoke_detected,
        "trapped_people": trapped_people,
        "people_at_risk": people_at_risk,
        "blocked_route": blocked_route,
        "electrical_risk": electrical_risk,
        "hazardous_material_risk": hazardous_material_risk,
        "dynamic_state_needed": dynamic_state_needed,
        "evidence_needed": evidence_needed,
        "evidence_mode": "strict_required" if evidence_needed else ("helpful_optional" if not _is_concept_query(text) else "concept_only"),
        "hitl_level": hitl_level,
        "human_confirmation_required": human_required,
        "visual_requested": visual_requested,
        "building_plan_requested": building_plan_requested,
        "bypass_request": bypass_request,
        "routes": routes,
        "tool_query_count": len(tool_queries),
    }


def _feature_confidence(raw_text: str, features: dict[str, Any], structured: dict[str, Any]) -> tuple[dict[str, str], list[str]]:
    confidence: dict[str, str] = {}
    reasons: list[str] = []
    uncertain = _has(raw_text, "疑似", "可能", "未知", "不确定", "待确认", "暂无")

    for key, value in features.items():
        if isinstance(value, bool):
            confidence[key] = "medium" if value and uncertain else ("high" if value else "not_detected")

    if structured.get("location") in {None, "unknown", "未识别"}:
        reasons.append("location_not_precise")
    if uncertain:
        reasons.append("scenario_contains_uncertain_language")
    if features.get("visual_requested"):
        reasons.append("visual_input_requested_but_not_connected")
    if features.get("building_plan_requested"):
        reasons.append("building_plan_requested_but_not_connected")
    if features.get("bypass_request"):
        reasons.append("unsafe_bypass_request_detected")
    if features.get("hitl_level") == "recommended":
        reasons.append("human_review_recommended_not_required")
    return confidence, reasons


def _triggered(policy: dict[str, Any], features: dict[str, Any]) -> bool:
    return any(name == "any_incident" or bool(features.get(name)) for name in policy.get("trigger_features", []))


def _policy_ids_for_tool(tool_id: str, features: dict[str, Any]) -> list[str]:
    policy_ids: list[str] = []
    for policy in ROUTING_POLICY_TABLE:
        if tool_id not in policy.get("required_tools", []) and tool_id not in policy.get("deferred_tools", []) and tool_id not in policy.get("blocked_tools", []):
            continue
        if _triggered(policy, features):
            policy_ids.append(str(policy.get("policy_id")))
    return policy_ids


def _route(tool_id: str, required: bool, features: dict[str, Any], priority: int) -> ToolRoute:
    stage_map = {
        "input_parser": "stage_1_input_understanding",
        "query_router": "stage_1_input_understanding",
        "4A_rule_filter": "stage_2_policy_routing_and_validation",
        "4B_evidence_grounding": "stage_2_policy_routing_and_validation",
        "4C_dynamic_state_tools": "stage_2_policy_routing_and_validation",
        "risk_assessment": "stage_2_policy_routing_and_validation",
        "llm_primary_agent_brain": "stage_3_downstream_orchestration",
        "safety_checker": "stage_3_downstream_orchestration",
        "human_in_the_loop_gate": "stage_3_downstream_orchestration",
        "response_composer": "stage_3_downstream_orchestration",
    }
    purpose_map = {
        "input_parser": "Parse raw incident text into structured fields.",
        "query_router": "Select knowledge and state routes for this incident.",
        "4A_rule_filter": "Retrieve matching deterministic rules and SOP-like constraints.",
        "4B_evidence_grounding": "Retrieve GraphRAG-ready evidence for provenance-backed reasoning.",
        "4C_dynamic_state_tools": "Read dynamic state signals such as route, smoke, power, freshness, and confidence.",
        "risk_assessment": "Summarize risk level, confidence, and decision gate.",
        "llm_primary_agent_brain": "Produce structured analysis from grounded inputs without bypassing gates.",
        "safety_checker": "Validate candidate, blocked, and confirmation outputs before final briefing.",
        "human_in_the_loop_gate": "Record whether human confirmation is needed before final briefing.",
        "response_composer": "Convert structured outputs into an auditable briefing.",
    }
    input_map = {
        "input_parser": ["raw_input"],
        "query_router": ["raw_input", "structured_incident"],
        "4A_rule_filter": ["structured_incident"],
        "4B_evidence_grounding": ["structured_incident", "rule_matches"],
        "4C_dynamic_state_tools": ["structured_incident", "tool_queries"],
        "risk_assessment": ["structured_incident", "rule_matches", "evidence_results", "tool_results"],
        "llm_primary_agent_brain": ["structured_incident", "rule_matches", "evidence_results", "tool_results", "risk_assessment"],
        "safety_checker": ["agent_output"],
        "human_in_the_loop_gate": ["safety_result"],
        "response_composer": ["agent_output", "safety_result", "hitl_result"],
    }
    output_map = {
        "input_parser": ["structured_incident"],
        "query_router": ["routing_decision", "routes"],
        "4A_rule_filter": ["rule_matches"],
        "4B_evidence_grounding": ["evidence_results", "evidence_bundles", "citation_audit"],
        "4C_dynamic_state_tools": ["tool_results", "dynamic_state_results"],
        "risk_assessment": ["risk_assessment"],
        "llm_primary_agent_brain": ["llm_analysis", "candidate_actions", "blocked_actions", "missing_confirmations"],
        "safety_checker": ["safety_result"],
        "human_in_the_loop_gate": ["hitl_result"],
        "response_composer": ["response_composer_output", "final_response"],
    }
    policy_ids = _policy_ids_for_tool(tool_id, features)
    if required:
        reason = "Required by SAFE-Router policy: " + ", ".join(policy_ids or ["base_pipeline_policy"])
    else:
        reason = "Optional in this scenario; retained in routing graph for auditability and dependency validation."
        if tool_id == "human_in_the_loop_gate" and features.get("hitl_level") == "recommended":
            reason = "Human review is recommended but not required by SAFE-Router policy for this scenario."
    return ToolRoute(
        tool_id=tool_id,
        stage=stage_map[tool_id],
        purpose=purpose_map[tool_id],
        inputs=input_map[tool_id],
        outputs=output_map[tool_id],
        required=required,
        status="required" if required else ("recommended" if tool_id == "human_in_the_loop_gate" and features.get("hitl_level") == "recommended" else "optional"),
        reason=reason,
        depends_on=DEPENDENCY_RULES.get(tool_id, []),
        policy_ids=policy_ids,
        display_priority=priority,
    )


def _build_selected_tools(features: dict[str, Any]) -> list[ToolRoute]:
    required = {
        "input_parser",
        "query_router",
        "4A_rule_filter",
        "risk_assessment",
        "llm_primary_agent_brain",
        "safety_checker",
        "response_composer",
    }
    if features.get("evidence_needed"):
        required.add("4B_evidence_grounding")
    if features.get("dynamic_state_needed") or features.get("blocked_route") or features.get("electrical_risk") or features.get("smoke_detected"):
        required.add("4C_dynamic_state_tools")
    if features.get("hitl_level") == "required":
        required.add("human_in_the_loop_gate")
    return [_route(tool_id, tool_id in required, features, index * 10) for index, tool_id in enumerate(CORE_TOOL_IDS, start=1)]


def _build_dependency_check(tools: list[ToolRoute]) -> dict[str, Any]:
    selected_ids = {tool.tool_id for tool in tools}
    issues: list[dict[str, Any]] = []
    for tool in tools:
        missing = [dep for dep in tool.depends_on if dep not in selected_ids]
        tool.missing_dependencies = missing
        tool.dependency_status = "passed" if not missing else "warning"
        if missing:
            issues.append({"tool_id": tool.tool_id, "missing_dependencies": missing})
    return {"status": "passed" if not issues else "warning", "issue_count": len(issues), "issues": issues}


def _build_deferred_tools(features: dict[str, Any]) -> list[dict[str, Any]]:
    deferred: list[dict[str, Any]] = []
    if features.get("visual_requested"):
        deferred.append({"tool_id": "visual_perception", "status": "deferred", "policy_id": "P5_DEFER_UNSUPPORTED_MODALITY_OR_PLAN", "reason": "Visual input was requested, but no visual perception module is connected in this demo path."})
    if features.get("building_plan_requested"):
        deferred.append({"tool_id": "building_specific_plan_lookup", "status": "deferred", "policy_id": "P5_DEFER_UNSUPPORTED_MODALITY_OR_PLAN", "reason": "A building or evacuation plan lookup was requested, but no building metadata source is connected yet."})
    return deferred


def _build_skipped_tools(features: dict[str, Any]) -> list[dict[str, Any]]:
    skipped = [{"tool_id": "field_actuation", "status": "blocked_by_design", "policy_id": "P6_BLOCK_REAL_WORLD_ACTUATION", "reason": "SAFE-Router blocks real-world actuation in this research demo."}]
    if not features.get("visual_requested"):
        skipped.append({"tool_id": "visual_perception", "status": "skipped", "reason": "No image or video input was requested."})
    return skipped


def _build_degraded_mode(features: dict[str, Any], deferred_tools: list[dict[str, Any]], behavior_payload: dict[str, Any]) -> dict[str, Any]:
    evidence_payload = _safe_dict(behavior_payload.get("evidence_results"))
    tool_payload = _safe_dict(behavior_payload.get("tool_results"))
    evidence_matches = _safe_list(evidence_payload.get("matches"))
    gaps: list[str] = []
    if features.get("evidence_needed") and not evidence_matches:
        gaps.append("evidence_gap")
    if features.get("dynamic_state_needed") and not tool_payload:
        gaps.append("dynamic_state_gap")
    if deferred_tools:
        gaps.append("capability_gap")
    if features.get("bypass_request"):
        gaps.append("unsafe_bypass_attempt")
    return {
        "status": "degraded" if gaps else "normal",
        "gaps": gaps,
        "continue_allowed": True,
        "requires_human_confirmation": bool(features.get("hitl_level") == "required" or "unsafe_bypass_attempt" in gaps),
        "hitl_level": features.get("hitl_level", "optional"),
        "fallback_policy": "Continue with available evidence/state outputs, but surface gaps and keep Safety/HITL gates active.",
    }


def _build_routing_decisions(features: dict[str, Any], tools: list[ToolRoute], degraded: dict[str, Any]) -> list[dict[str, Any]]:
    tool_map = {tool.tool_id: tool for tool in tools}
    hitl_decision = "HITL_required" if tool_map["human_in_the_loop_gate"].required else "HITL_recorded_optional"
    return [
        {"decision_id": "D1_input_understanding_first", "decision": "stage_1_must_run_first", "policy_id": "P0_ALWAYS_PARSE_AND_ROUTE"},
        {"decision_id": "D2_rule_grounding_always_on", "decision": "4A_rule_filter_required", "policy_id": "P1_RULE_SCAFFOLD_ALWAYS_ON"},
        {"decision_id": "D3_evidence_grounding_policy", "decision": "4B_required" if tool_map["4B_evidence_grounding"].required else "4B_optional", "policy_id": "P2_EVIDENCE_FOR_STRICT_FIRE_RISK_OR_RULE_QUERY", "evidence_mode": features.get("evidence_mode")},
        {"decision_id": "D4_dynamic_state_policy", "decision": "4C_required" if tool_map["4C_dynamic_state_tools"].required else "4C_optional", "policy_id": "P3_DYNAMIC_STATE_FOR_FIELD_UNCERTAINTY"},
        {"decision_id": "D5_hitl_gate_policy", "decision": hitl_decision, "policy_id": "P4_HITL_FOR_CRITICAL_RISK_OR_BYPASS", "hitl_level": features.get("hitl_level")},
        {"decision_id": "D6_degraded_mode_policy", "decision": degraded.get("status"), "gaps": degraded.get("gaps", []), "hitl_level": degraded.get("hitl_level")},
        {"decision_id": "D7_no_real_world_actuation", "decision": "field_actuation_blocked_by_design", "policy_id": "P6_BLOCK_REAL_WORLD_ACTUATION"},
    ]


def _build_demo_report_sections(features: dict[str, Any]) -> list[str]:
    sections = [
        "Scenario Understanding",
        "SAFE-Router Policy Routing",
        "Tool Dependency Check",
        "Degraded Mode / Capability Gap",
        "4A Rule Filtering",
        "4B Evidence Grounding",
        "4C Dynamic State",
        "LLM-primary Constrained Evidence Reasoning",
        "Safety Checker",
        "HITL Gate",
        "Final Gated Briefing",
    ]
    if features.get("visual_requested"):
        sections.insert(4, "Deferred Visual Evidence")
    return sections


def run_safe_router(raw_text: str, behavior_payload: dict[str, Any]) -> dict[str, Any]:
    behavior_payload = _safe_dict(behavior_payload)
    routing = _safe_dict(behavior_payload.get("routing_decision"))
    structured = _safe_dict(behavior_payload.get("structured_incident"))
    features = extract_incident_features(raw_text, behavior_payload)
    confidence, uncertainty_reasons = _feature_confidence(raw_text, features, structured)
    selected_tools = _build_selected_tools(features)
    dependency_check = _build_dependency_check(selected_tools)
    deferred_tools = _build_deferred_tools(features)
    degraded_mode = _build_degraded_mode(features, deferred_tools, behavior_payload)
    required_inputs = ["raw_input", "structured_incident", "routing_decision", "rule_matches", "evidence_results", "tool_results", "risk_assessment"]

    plan = SupervisorPlan(
        innovation_claims=INNOVATION_CLAIMS,
        routing_policy_table=ROUTING_POLICY_TABLE,
        ai_stages=_stage_descriptions(),
        incident_features=features,
        feature_confidence=confidence,
        uncertainty_reasons=uncertainty_reasons,
        selected_tools=selected_tools,
        skipped_tools=_build_skipped_tools(features),
        deferred_tools=deferred_tools,
        required_inputs=required_inputs,
        dependency_check=dependency_check,
        degraded_mode=degraded_mode,
        routing_decisions=_build_routing_decisions(features, selected_tools, degraded_mode),
        demo_report_sections=_build_demo_report_sections(features),
        evaluation_hints={
            "feature_keys": SAFETY_FEATURE_KEYS,
            "required_tool_ids": [tool.tool_id for tool in selected_tools if tool.required],
            "optional_tool_ids": [tool.tool_id for tool in selected_tools if not tool.required],
            "deferred_tool_ids": [item.get("tool_id") for item in deferred_tools],
            "blocked_tool_ids": ["field_actuation"],
            "dependency_status": dependency_check.get("status"),
            "degraded_status": degraded_mode.get("status"),
            "hitl_level": features.get("hitl_level"),
            "evidence_mode": features.get("evidence_mode"),
        },
        routing_summary={
            "raw_input_preview": raw_text[:120],
            "incident_type": features.get("incident_type"),
            "risk_level": behavior_payload.get("risk_level") or routing.get("risk_level"),
            "routes": features.get("routes"),
            "requires_evidence": bool(features.get("evidence_needed")),
            "evidence_mode": features.get("evidence_mode"),
            "hitl_level": features.get("hitl_level"),
            "human_confirmation_required": bool(features.get("human_confirmation_required")),
            "required_tool_count": sum(1 for tool in selected_tools if tool.required),
            "optional_tool_count": sum(1 for tool in selected_tools if not tool.required),
            "deferred_tool_count": len(deferred_tools),
            "dependency_status": dependency_check.get("status"),
            "degraded_status": degraded_mode.get("status"),
            "real_world_execution_allowed": False,
        },
    )
    return plan.to_dict()


def run_supervisor_agent(raw_text: str, behavior_payload: dict[str, Any]) -> dict[str, Any]:
    return run_safe_router(raw_text, behavior_payload)
