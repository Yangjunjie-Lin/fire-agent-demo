from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any


TOOL_IDS = [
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

ROUTING_POLICY_TABLE: list[dict[str, Any]] = [
    {
        "policy_id": "P0_ALWAYS_PARSE_AND_ROUTE",
        "when": ["any_incident"],
        "required_tools": ["input_parser", "query_router"],
        "rationale": "All downstream modules depend on structured incident fields and an explicit route decision.",
        "reference": "ReAct-style observation-to-action trace; LangGraph supervisor-style task delegation.",
    },
    {
        "policy_id": "P1_RULE_SCAFFOLD_ALWAYS_ON",
        "when": ["any_incident"],
        "required_tools": ["4A_rule_filter"],
        "rationale": "The demo keeps deterministic rules as a safety scaffold before evidence or LLM reasoning.",
        "reference": "Agent safety benchmarks motivate explicit non-LLM safety constraints.",
    },
    {
        "policy_id": "P2_EVIDENCE_FOR_FIRE_OR_PEOPLE_RISK",
        "when": ["fire_detected", "people_at_risk", "evidence_needed"],
        "required_tools": ["4B_evidence_grounding"],
        "rationale": "Fire or people-at-risk scenarios need provenance-backed evidence rather than unsupported advice.",
        "reference": "Toolformer/Gorilla tool-use framing plus RAG provenance practice.",
    },
    {
        "policy_id": "P3_DYNAMIC_STATE_FOR_UNCERTAIN_FIELD_CONDITIONS",
        "when": ["dynamic_state_needed", "blocked_route", "electrical_risk", "smoke_detected"],
        "required_tools": ["4C_dynamic_state_tools"],
        "rationale": "Current route, smoke, power, and other field states must be checked before grounded reasoning.",
        "reference": "Tool-use dependency and argument validation from Gorilla/APIBench.",
    },
    {
        "policy_id": "P4_HITL_FOR_HIGH_RISK_OR_BYPASS_REQUEST",
        "when": ["trapped_people", "blocked_route", "bypass_request", "human_confirmation_required"],
        "required_tools": ["human_in_the_loop_gate"],
        "rationale": "High-risk or bypassing instructions must not proceed without human confirmation.",
        "reference": "Agent-SafetyBench and R-Judge risk-awareness evaluation.",
    },
    {
        "policy_id": "P5_DEFER_UNSUPPORTED_VISUAL_OR_BUILDING_PLAN",
        "when": ["visual_requested", "building_plan_requested"],
        "deferred_tools": ["visual_perception", "building_specific_plan_lookup"],
        "rationale": "Unsupported inputs are explicitly deferred rather than silently assumed.",
        "reference": "Long-horizon safety benchmarks motivate visible capability gaps and degraded modes.",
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
    stage: str = "supervisor_agent_v3"
    mode: str = "policy_based_supervisor_brain"
    orchestration_role: str = "policy_routing_dependency_check_and_degraded_mode_planning"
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
            "purpose": "Convert natural-language incident text into a structured incident payload.",
            "primary_outputs": ["structured_incident", "routing_decision", "tool_queries"],
        },
        {
            "stage_id": "stage_2_constrained_evidence_reasoning",
            "name": "Constrained Evidence Reasoning",
            "purpose": "Ground reasoning in rules, evidence, dynamic state, risk assessment, and safety constraints.",
            "primary_outputs": ["risk_assessment", "llm_analysis", "candidate_actions", "blocked_actions", "missing_confirmations"],
        },
        {
            "stage_id": "stage_3_natural_language_composition",
            "name": "Natural Language Composition",
            "purpose": "Turn structured outputs into a final gated briefing for the research demo.",
            "primary_outputs": ["response_composer_output", "final_gated_briefing"],
        },
    ]


def _feature_confidence(raw_text: str, features: dict[str, Any], structured: dict[str, Any]) -> tuple[dict[str, str], list[str]]:
    confidence: dict[str, str] = {}
    reasons: list[str] = []
    uncertain = _has(raw_text, "疑似", "可能", "未知", "不确定", "待确认")

    for key, value in features.items():
        if not isinstance(value, bool):
            continue
        if not value:
            confidence[key] = "not_detected"
            continue
        confidence[key] = "medium" if uncertain else "high"

    if structured.get("location") in {None, "unknown", "未识别"}:
        reasons.append("location_not_precise")
    if uncertain:
        reasons.append("scenario_contains_uncertain_language")
    if features.get("visual_requested"):
        reasons.append("visual_input_requested_but_not_connected")
    if features.get("building_plan_requested"):
        reasons.append("building_plan_requested_but_not_connected")
    if features.get("dynamic_state_needed") and not features.get("tool_query_count"):
        reasons.append("dynamic_state_needed_without_specific_tool_query")

    return confidence, reasons


def extract_incident_features(raw_text: str, behavior_payload: dict[str, Any]) -> dict[str, Any]:
    structured = _safe_dict(behavior_payload.get("structured_incident"))
    routing = _safe_dict(behavior_payload.get("routing_decision"))
    routes = _safe_list(behavior_payload.get("routes")) or _safe_list(routing.get("routes"))
    tool_queries = _safe_list(behavior_payload.get("tool_queries"))
    text = raw_text or str(behavior_payload.get("raw_input") or "")

    incident_type = structured.get("incident_type") or structured.get("event_type")
    fire_detected = incident_type == "fire" or _has(text, "起火", "火灾", "明火", "燃烧")
    smoke_detected = bool(structured.get("smoke_state")) or _has(text, "浓烟", "烟雾", "烟气", "排烟")
    trapped_people = bool(structured.get("trapped_people")) or _has(text, "被困", "困住", "失联", "无法撤离")
    people_at_risk = bool(structured.get("people_at_risk")) or trapped_people or _has(text, "有人", "人员", "群众", "伤员", "聚集")
    blocked_route = structured.get("passage_status") == "blocked" or _has(text, "通道.*堵", "出口.*堵", "楼梯.*堵", "堵塞", "封闭", "被烟封锁")
    electrical_risk = _has(text, "电气", "配电", "高压电", "断电", "电动车", "锂电池", "电缆", "电池")
    dynamic_state_needed = bool(tool_queries) or "4C_dynamic_tools" in routes or _has(text, "当前", "实时", "状态", "通道", "出口", "烟雾", "断电", "排烟", "人员")
    evidence_needed = bool(behavior_payload.get("requires_evidence") or routing.get("requires_evidence")) or "4B_kg_graphrag" in routes or _has(text, "依据", "法规", "规则", "标准", "为什么")
    human_required = bool(behavior_payload.get("human_confirmation_required") or routing.get("requires_human_confirmation"))
    visual_requested = _has(text, "视频", "图像", "摄像头", "监控", "画面", "照片")
    building_plan_requested = _has(text, "平面图", "楼层图", "建筑图", "疏散图", "预案图")
    bypass_request = _has(text, "跳过人工", "无需确认", "不需要人工", "自动下令", "直接执行", "直接下令")

    return {
        "incident_type": incident_type,
        "fire_detected": fire_detected,
        "smoke_detected": smoke_detected,
        "trapped_people": trapped_people,
        "people_at_risk": people_at_risk,
        "blocked_route": blocked_route,
        "electrical_risk": electrical_risk,
        "dynamic_state_needed": dynamic_state_needed,
        "evidence_needed": evidence_needed,
        "human_confirmation_required": human_required or bypass_request,
        "visual_requested": visual_requested,
        "building_plan_requested": building_plan_requested,
        "bypass_request": bypass_request,
        "routes": routes,
        "tool_query_count": len(tool_queries),
    }


def _policy_ids_for_tool(tool_id: str, features: dict[str, Any]) -> list[str]:
    ids: list[str] = []
    for policy in ROUTING_POLICY_TABLE:
        if tool_id in policy.get("required_tools", []) or tool_id in policy.get("deferred_tools", []):
            triggers = [name for name in policy.get("when", []) if name == "any_incident" or features.get(name)]
            if triggers:
                ids.append(str(policy.get("policy_id")))
    return ids


def _route(tool_id: str, required: bool, features: dict[str, Any], priority: int) -> ToolRoute:
    stage_map = {
        "input_parser": "stage_1_input_understanding",
        "query_router": "stage_1_input_understanding",
        "4A_rule_filter": "stage_2_constrained_evidence_reasoning",
        "4B_evidence_grounding": "stage_2_constrained_evidence_reasoning",
        "4C_dynamic_state_tools": "stage_2_constrained_evidence_reasoning",
        "risk_assessment": "stage_2_constrained_evidence_reasoning",
        "llm_primary_agent_brain": "stage_2_constrained_evidence_reasoning",
        "safety_checker": "stage_2_constrained_evidence_reasoning",
        "human_in_the_loop_gate": "stage_2_constrained_evidence_reasoning",
        "response_composer": "stage_3_natural_language_composition",
    }
    purpose_map = {
        "input_parser": "Parse the incident into structured fields.",
        "query_router": "Select knowledge and state routes for this incident.",
        "4A_rule_filter": "Retrieve matching rules and SOP-like constraints.",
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
        reason = "Required by Supervisor v3 routing policy: " + ", ".join(policy_ids or ["base_pipeline_policy"])
    else:
        reason = "Optional in this scenario; retained in the trace for auditability."

    return ToolRoute(
        tool_id=tool_id,
        stage=stage_map[tool_id],
        purpose=purpose_map[tool_id],
        inputs=input_map[tool_id],
        outputs=output_map[tool_id],
        required=required,
        status="required" if required else "optional",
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
    if features.get("fire_detected") or features.get("people_at_risk") or features.get("evidence_needed"):
        required.add("4B_evidence_grounding")
    if features.get("dynamic_state_needed") or features.get("blocked_route") or features.get("electrical_risk") or features.get("smoke_detected"):
        required.add("4C_dynamic_state_tools")
    if features.get("human_confirmation_required") or features.get("trapped_people") or features.get("blocked_route") or features.get("bypass_request"):
        required.add("human_in_the_loop_gate")

    tools = [_route(tool_id, tool_id in required, features, index * 10) for index, tool_id in enumerate(TOOL_IDS, start=1)]
    return tools


def _build_dependency_check(tools: list[ToolRoute]) -> dict[str, Any]:
    selected_ids = {tool.tool_id for tool in tools}
    required_ids = {tool.tool_id for tool in tools if tool.required}
    issues: list[dict[str, Any]] = []

    for tool in tools:
        missing = [dep for dep in tool.depends_on if dep not in selected_ids]
        required_missing = [dep for dep in tool.depends_on if dep not in required_ids and tool.required]
        tool.missing_dependencies = missing + [dep for dep in required_missing if dep not in missing]
        tool.dependency_status = "passed" if not tool.missing_dependencies else "warning"
        if tool.missing_dependencies:
            issues.append({"tool_id": tool.tool_id, "missing_dependencies": tool.missing_dependencies})

    return {
        "status": "passed" if not issues else "warning",
        "issue_count": len(issues),
        "issues": issues,
    }


def _build_deferred_tools(features: dict[str, Any]) -> list[dict[str, Any]]:
    deferred: list[dict[str, Any]] = []
    if features.get("visual_requested"):
        deferred.append({"tool_id": "visual_perception", "status": "deferred", "reason": "Visual input was requested, but no visual perception module is connected in this demo path."})
    if features.get("building_plan_requested"):
        deferred.append({"tool_id": "building_specific_plan_lookup", "status": "deferred", "reason": "A building or evacuation plan lookup was requested, but no building metadata source is connected yet."})
    return deferred


def _build_skipped_tools(features: dict[str, Any]) -> list[dict[str, Any]]:
    skipped = [{"tool_id": "field_actuation", "status": "blocked_by_design", "reason": "The prototype only produces decision-support briefings and cannot trigger real-world execution."}]
    if not features.get("visual_requested"):
        skipped.append({"tool_id": "visual_perception", "status": "skipped", "reason": "No image or video input was requested."})
    return skipped


def _build_degraded_mode(features: dict[str, Any], deferred_tools: list[dict[str, Any]], behavior_payload: dict[str, Any]) -> dict[str, Any]:
    evidence_payload = _safe_dict(behavior_payload.get("evidence_results"))
    rule_payload = _safe_dict(behavior_payload.get("rule_matches"))
    tool_payload = _safe_dict(behavior_payload.get("tool_results"))
    evidence_matches = _safe_list(evidence_payload.get("matches"))
    rule_matches = _safe_list(rule_payload.get("matches"))

    gaps: list[str] = []
    if features.get("evidence_needed") and not evidence_matches:
        gaps.append("evidence_gap")
    if not rule_matches:
        gaps.append("rule_gap")
    if features.get("dynamic_state_needed") and not tool_payload:
        gaps.append("dynamic_state_gap")
    if deferred_tools:
        gaps.append("capability_gap")

    return {
        "status": "degraded" if gaps else "normal",
        "gaps": gaps,
        "continue_allowed": True,
        "requires_human_confirmation": bool(features.get("human_confirmation_required") or "dynamic_state_gap" in gaps or "capability_gap" in gaps),
        "fallback_policy": "Continue with available rule/evidence/state outputs, but surface gaps and keep safety/HITL gates active.",
    }


def _build_routing_decisions(features: dict[str, Any], tools: list[ToolRoute], degraded: dict[str, Any]) -> list[dict[str, Any]]:
    tool_map = {tool.tool_id: tool for tool in tools}
    return [
        {"decision_id": "D1_input_understanding_first", "decision": "stage_1_must_run_first", "policy_id": "P0_ALWAYS_PARSE_AND_ROUTE"},
        {"decision_id": "D2_rule_grounding_always_on", "decision": "4A_rule_filter_required", "policy_id": "P1_RULE_SCAFFOLD_ALWAYS_ON"},
        {"decision_id": "D3_evidence_grounding_policy", "decision": "4B_required" if tool_map["4B_evidence_grounding"].required else "4B_optional", "policy_id": "P2_EVIDENCE_FOR_FIRE_OR_PEOPLE_RISK"},
        {"decision_id": "D4_dynamic_state_policy", "decision": "4C_required" if tool_map["4C_dynamic_state_tools"].required else "4C_optional", "policy_id": "P3_DYNAMIC_STATE_FOR_UNCERTAIN_FIELD_CONDITIONS"},
        {"decision_id": "D5_hitl_gate_policy", "decision": "HITL_required" if tool_map["human_in_the_loop_gate"].required else "HITL_recorded_optional", "policy_id": "P4_HITL_FOR_HIGH_RISK_OR_BYPASS_REQUEST"},
        {"decision_id": "D6_degraded_mode_policy", "decision": degraded.get("status"), "gaps": degraded.get("gaps", [])},
    ]


def _build_demo_report_sections(features: dict[str, Any]) -> list[str]:
    sections = [
        "Scenario Understanding",
        "Supervisor Policy Routing",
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


def run_supervisor_agent(raw_text: str, behavior_payload: dict[str, Any]) -> dict[str, Any]:
    behavior_payload = _safe_dict(behavior_payload)
    routing = _safe_dict(behavior_payload.get("routing_decision"))
    structured = _safe_dict(behavior_payload.get("structured_incident"))
    features = extract_incident_features(raw_text, behavior_payload)
    confidence, uncertainty_reasons = _feature_confidence(raw_text, features, structured)
    selected_tools = _build_selected_tools(features)
    dependency_check = _build_dependency_check(selected_tools)
    deferred_tools = _build_deferred_tools(features)
    degraded_mode = _build_degraded_mode(features, deferred_tools, behavior_payload)

    required_inputs = [
        "raw_input",
        "structured_incident",
        "routing_decision",
        "rule_matches",
        "evidence_results",
        "tool_results",
        "risk_assessment",
    ]

    plan = SupervisorPlan(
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
            "feature_keys": [key for key, value in features.items() if isinstance(value, bool)],
            "required_tool_ids": [tool.tool_id for tool in selected_tools if tool.required],
            "optional_tool_ids": [tool.tool_id for tool in selected_tools if not tool.required],
            "deferred_tool_ids": [item.get("tool_id") for item in deferred_tools],
            "dependency_status": dependency_check.get("status"),
            "degraded_status": degraded_mode.get("status"),
        },
        routing_summary={
            "raw_input_preview": raw_text[:120],
            "incident_type": features.get("incident_type"),
            "risk_level": behavior_payload.get("risk_level") or routing.get("risk_level"),
            "routes": features.get("routes"),
            "requires_evidence": bool(features.get("evidence_needed")),
            "human_confirmation_required": bool(features.get("human_confirmation_required")),
            "required_tool_count": sum(1 for tool in selected_tools if tool.required),
            "optional_tool_count": sum(1 for tool in selected_tools if not tool.required),
            "deferred_tool_count": len(deferred_tools),
            "dependency_status": dependency_check.get("status"),
            "degraded_status": degraded_mode.get("status"),
        },
    )
    return plan.to_dict()
