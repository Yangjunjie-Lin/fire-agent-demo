from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any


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
    display_priority: int = 50

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SupervisorPlan:
    stage: str = "supervisor_agent_v2"
    mode: str = "adaptive_tool_routing_trace"
    orchestration_role: str = "tool_routing_and_flow_planning"
    ai_stages: list[dict[str, Any]] = field(default_factory=list)
    incident_features: dict[str, Any] = field(default_factory=dict)
    selected_tools: list[ToolRoute] = field(default_factory=list)
    skipped_tools: list[dict[str, Any]] = field(default_factory=list)
    deferred_tools: list[dict[str, Any]] = field(default_factory=list)
    required_inputs: list[str] = field(default_factory=list)
    routing_decisions: list[dict[str, Any]] = field(default_factory=list)
    routing_summary: dict[str, Any] = field(default_factory=dict)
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


def _extract_incident_features(raw_text: str, behavior_payload: dict[str, Any]) -> dict[str, Any]:
    structured = _safe_dict(behavior_payload.get("structured_incident"))
    routing = _safe_dict(behavior_payload.get("routing_decision"))
    routes = _safe_list(behavior_payload.get("routes")) or _safe_list(routing.get("routes"))
    tool_queries = _safe_list(behavior_payload.get("tool_queries"))
    text = raw_text or str(behavior_payload.get("raw_input") or "")

    incident_type = structured.get("incident_type") or structured.get("event_type")
    fire_detected = incident_type == "fire" or _has(text, "起火", "火灾", "明火", "燃烧")
    smoke_detected = bool(structured.get("smoke_state")) or _has(text, "浓烟", "烟雾", "烟气")
    trapped_people = bool(structured.get("trapped_people")) or _has(text, "被困", "困住", "失联", "无法撤离")
    people_at_risk = bool(structured.get("people_at_risk")) or trapped_people or _has(text, "有人", "人员", "群众", "伤员")
    blocked_route = structured.get("passage_status") == "blocked" or _has(text, "通道.*堵", "出口.*堵", "楼梯.*堵", "堵塞", "封闭")
    electrical_risk = _has(text, "电气", "配电", "高压电", "断电", "电动车", "锂电池", "电缆")
    dynamic_state_needed = bool(tool_queries) or "4C_dynamic_tools" in routes or _has(text, "当前", "实时", "状态", "通道", "出口", "烟雾", "断电", "人员")
    evidence_needed = bool(behavior_payload.get("requires_evidence") or routing.get("requires_evidence")) or "4B_kg_graphrag" in routes
    human_required = bool(behavior_payload.get("human_confirmation_required") or routing.get("requires_human_confirmation"))
    visual_requested = _has(text, "视频", "图像", "摄像头", "监控", "画面", "照片")
    building_plan_requested = _has(text, "平面图", "楼层图", "建筑图", "疏散图", "预案图")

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
        "human_confirmation_required": human_required,
        "visual_requested": visual_requested,
        "building_plan_requested": building_plan_requested,
        "routes": routes,
        "tool_query_count": len(tool_queries),
    }


def _route(
    *,
    tool_id: str,
    stage: str,
    purpose: str,
    inputs: list[str],
    outputs: list[str],
    required: bool,
    reason: str,
    depends_on: list[str] | None = None,
    display_priority: int = 50,
) -> ToolRoute:
    return ToolRoute(
        tool_id=tool_id,
        stage=stage,
        purpose=purpose,
        inputs=inputs,
        outputs=outputs,
        required=required,
        status="required" if required else "optional",
        reason=reason,
        depends_on=depends_on or [],
        display_priority=display_priority,
    )


def _build_selected_tools(features: dict[str, Any]) -> list[ToolRoute]:
    evidence_required = bool(features.get("evidence_needed") or features.get("fire_detected") or features.get("people_at_risk"))
    dynamic_required = bool(features.get("dynamic_state_needed") or features.get("blocked_route") or features.get("electrical_risk"))
    hitl_required = bool(features.get("human_confirmation_required") or features.get("trapped_people") or features.get("blocked_route"))

    tools = [
        _route(
            tool_id="input_parser",
            stage="stage_1_input_understanding",
            purpose="Parse the incident into structured fields.",
            inputs=["raw_input"],
            outputs=["structured_incident"],
            required=True,
            reason="Every online run starts with structured incident extraction.",
            display_priority=10,
        ),
        _route(
            tool_id="query_router",
            stage="stage_1_input_understanding",
            purpose="Select knowledge and state routes for this incident.",
            inputs=["raw_input", "structured_incident"],
            outputs=["routing_decision", "routes"],
            required=True,
            reason="Routing is needed before 4A/4B/4C grounding.",
            depends_on=["input_parser"],
            display_priority=20,
        ),
        _route(
            tool_id="4A_rule_filter",
            stage="stage_2_constrained_evidence_reasoning",
            purpose="Retrieve matching rules and SOP-like constraints.",
            inputs=["structured_incident"],
            outputs=["rule_matches"],
            required=True,
            reason="4A remains the deterministic rule and constraint entry point.",
            depends_on=["input_parser", "query_router"],
            display_priority=30,
        ),
        _route(
            tool_id="4B_evidence_grounding",
            stage="stage_2_constrained_evidence_reasoning",
            purpose="Retrieve GraphRAG-ready evidence chunks for provenance-backed reasoning.",
            inputs=["structured_incident", "rule_matches"],
            outputs=["evidence_results", "evidence_bundles", "citation_audit"],
            required=evidence_required,
            reason="Required for fire, people-at-risk, or evidence-seeking incidents; optional for simple static queries.",
            depends_on=["input_parser", "4A_rule_filter"],
            display_priority=40,
        ),
        _route(
            tool_id="4C_dynamic_state_tools",
            stage="stage_2_constrained_evidence_reasoning",
            purpose="Read dynamic state signals such as route, smoke, power, freshness, and confidence.",
            inputs=["structured_incident", "tool_queries"],
            outputs=["tool_results", "dynamic_state_results"],
            required=dynamic_required,
            reason="Required when current field state, route status, electrical risk, or dynamic uncertainty appears in the incident.",
            depends_on=["input_parser", "query_router"],
            display_priority=50,
        ),
        _route(
            tool_id="risk_assessment",
            stage="stage_2_constrained_evidence_reasoning",
            purpose="Summarize risk level, confidence, and decision gate.",
            inputs=["structured_incident", "rule_matches", "evidence_results", "tool_results"],
            outputs=["risk_assessment"],
            required=True,
            reason="Risk and confidence are required before constrained reasoning.",
            depends_on=["4A_rule_filter", "4B_evidence_grounding", "4C_dynamic_state_tools"],
            display_priority=60,
        ),
        _route(
            tool_id="llm_primary_agent_brain",
            stage="stage_2_constrained_evidence_reasoning",
            purpose="Produce structured analysis from grounded inputs without bypassing gates.",
            inputs=["structured_incident", "rule_matches", "evidence_results", "tool_results", "risk_assessment"],
            outputs=["llm_analysis", "candidate_actions", "blocked_actions", "missing_confirmations"],
            required=True,
            reason="This is the default online reasoning core for the current demo stage.",
            depends_on=["risk_assessment"],
            display_priority=70,
        ),
        _route(
            tool_id="safety_checker",
            stage="stage_2_constrained_evidence_reasoning",
            purpose="Validate candidate, blocked, and confirmation outputs before final briefing.",
            inputs=["agent_output"],
            outputs=["safety_result"],
            required=True,
            reason="Safety checking is a non-bypassable gate in the research prototype.",
            depends_on=["llm_primary_agent_brain"],
            display_priority=80,
        ),
        _route(
            tool_id="human_in_the_loop_gate",
            stage="stage_2_constrained_evidence_reasoning",
            purpose="Record whether human confirmation is needed before final briefing.",
            inputs=["safety_result"],
            outputs=["hitl_result"],
            required=hitl_required,
            reason="Required when people-at-risk, blocked routes, or high uncertainty appear.",
            depends_on=["safety_checker"],
            display_priority=90,
        ),
        _route(
            tool_id="response_composer",
            stage="stage_3_natural_language_composition",
            purpose="Convert structured outputs into an auditable briefing.",
            inputs=["agent_output", "safety_result", "hitl_result"],
            outputs=["response_composer_output", "final_response"],
            required=True,
            reason="The final demo output should be readable and audit-friendly.",
            depends_on=["safety_checker", "human_in_the_loop_gate"],
            display_priority=100,
        ),
    ]
    return sorted(tools, key=lambda tool: tool.display_priority)


def _build_deferred_tools(features: dict[str, Any]) -> list[dict[str, Any]]:
    deferred: list[dict[str, Any]] = []
    if features.get("visual_requested"):
        deferred.append(
            {
                "tool_id": "visual_perception",
                "status": "deferred",
                "reason": "Visual input was requested, but the current online demo path is text-first.",
                "future_use": "Connect image/video fire and smoke perception later.",
            }
        )
    if features.get("building_plan_requested"):
        deferred.append(
            {
                "tool_id": "building_specific_plan_lookup",
                "status": "deferred",
                "reason": "A plan lookup was implied, but building-specific metadata is not connected in v2.",
                "future_use": "Connect floor-plan and evacuation-plan records later.",
            }
        )
    return deferred


def _build_skipped_tools(features: dict[str, Any]) -> list[dict[str, Any]]:
    skipped = []
    if not features.get("visual_requested"):
        skipped.append(
            {
                "tool_id": "visual_perception",
                "status": "skipped",
                "reason": "No image or video input is present in the current online demo path.",
                "future_use": "Can be enabled later for smoke/fire visual evidence.",
            }
        )
    skipped.append(
        {
            "tool_id": "field_actuation",
            "status": "blocked_by_design",
            "reason": "The prototype only produces research-demo decision-support briefings.",
            "future_use": "Not enabled for this project stage.",
        }
    )
    return skipped


def _build_routing_decisions(features: dict[str, Any], selected_tools: list[ToolRoute]) -> list[dict[str, Any]]:
    return [
        {
            "decision_id": "D1_input_understanding_first",
            "decision": "stage_1_must_run_first",
            "reason": "All downstream grounding depends on structured incident fields.",
        },
        {
            "decision_id": "D2_rule_grounding_always_on",
            "decision": "4A_rule_filter_required",
            "reason": "The demo keeps a deterministic rule scaffold for traceable constraints.",
        },
        {
            "decision_id": "D3_evidence_grounding_policy",
            "decision": "4B_required" if any(t.tool_id == "4B_evidence_grounding" and t.required for t in selected_tools) else "4B_optional",
            "reason": "Evidence is required for fire, people-at-risk, or evidence-seeking incidents.",
            "trigger_features": {
                "fire_detected": features.get("fire_detected"),
                "people_at_risk": features.get("people_at_risk"),
                "evidence_needed": features.get("evidence_needed"),
            },
        },
        {
            "decision_id": "D4_dynamic_state_policy",
            "decision": "4C_required" if any(t.tool_id == "4C_dynamic_state_tools" and t.required for t in selected_tools) else "4C_optional",
            "reason": "Dynamic state is required when current state, route, smoke, or electrical risk appears.",
            "trigger_features": {
                "dynamic_state_needed": features.get("dynamic_state_needed"),
                "blocked_route": features.get("blocked_route"),
                "electrical_risk": features.get("electrical_risk"),
            },
        },
        {
            "decision_id": "D5_gate_policy",
            "decision": "HITL_required" if features.get("human_confirmation_required") or features.get("trapped_people") or features.get("blocked_route") else "HITL_recorded_optional",
            "reason": "Human confirmation is required for high-risk or uncertain incidents.",
        },
    ]


def _build_demo_report_sections(features: dict[str, Any]) -> list[str]:
    sections = [
        "Scenario Understanding",
        "Supervisor Tool Routing",
        "4A Rule Filtering",
        "4B Evidence Grounding",
        "4C Dynamic State",
        "LLM-primary Constrained Evidence Reasoning",
        "Safety Checker",
        "HITL Gate",
        "Final Gated Briefing",
    ]
    if features.get("visual_requested"):
        sections.insert(5, "Deferred Visual Evidence")
    return sections


def run_supervisor_agent(raw_text: str, behavior_payload: dict[str, Any]) -> dict[str, Any]:
    """Build an adaptive v2 routing trace for the online demo.

    The supervisor records what should be called and why. It does not replace
    the LLM brain, safety checker, or HITL gate; it makes their orchestration
    explicit for demo and audit purposes.
    """
    behavior_payload = _safe_dict(behavior_payload)
    routing = _safe_dict(behavior_payload.get("routing_decision"))
    features = _extract_incident_features(raw_text, behavior_payload)
    selected_tools = _build_selected_tools(features)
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
        ai_stages=_stage_descriptions(),
        incident_features=features,
        selected_tools=selected_tools,
        skipped_tools=_build_skipped_tools(features),
        deferred_tools=_build_deferred_tools(features),
        required_inputs=required_inputs,
        routing_decisions=_build_routing_decisions(features, selected_tools),
        demo_report_sections=_build_demo_report_sections(features),
        routing_summary={
            "raw_input_preview": raw_text[:120],
            "incident_type": features.get("incident_type"),
            "risk_level": behavior_payload.get("risk_level") or routing.get("risk_level"),
            "routes": features.get("routes"),
            "requires_evidence": bool(features.get("evidence_needed")),
            "human_confirmation_required": bool(features.get("human_confirmation_required")),
            "required_tool_count": sum(1 for tool in selected_tools if tool.required),
            "optional_tool_count": sum(1 for tool in selected_tools if not tool.required),
            "deferred_tool_count": len(_build_deferred_tools(features)),
        },
    )
    return plan.to_dict()
