from __future__ import annotations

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
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SupervisorPlan:
    stage: str = "supervisor_agent_v1"
    mode: str = "deterministic_tool_routing_trace"
    orchestration_role: str = "tool_routing_and_flow_planning"
    ai_stages: list[dict[str, Any]] = field(default_factory=list)
    selected_tools: list[ToolRoute] = field(default_factory=list)
    skipped_tools: list[dict[str, Any]] = field(default_factory=list)
    required_inputs: list[str] = field(default_factory=list)
    routing_summary: dict[str, Any] = field(default_factory=dict)
    next_stage: str = "llm_primary_agent_brain"

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["selected_tools"] = [tool.to_dict() for tool in self.selected_tools]
        return payload


def _safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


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


def _build_selected_tools(behavior_payload: dict[str, Any]) -> list[ToolRoute]:
    structured = _safe_dict(behavior_payload.get("structured_incident"))
    routing = _safe_dict(behavior_payload.get("routing_decision"))
    routes = set(_safe_list(behavior_payload.get("routes")) or _safe_list(routing.get("routes")))
    tool_queries = _safe_list(behavior_payload.get("tool_queries"))
    requires_evidence = bool(behavior_payload.get("requires_evidence") or routing.get("requires_evidence"))
    human_required = bool(behavior_payload.get("human_confirmation_required") or routing.get("requires_human_confirmation"))

    tools: list[ToolRoute] = [
        ToolRoute(
            tool_id="input_parser",
            stage="stage_1_input_understanding",
            purpose="Parse the incident into structured fields.",
            inputs=["raw_input"],
            outputs=["structured_incident"],
            reason="Every online run starts with structured incident extraction.",
        ),
        ToolRoute(
            tool_id="query_router",
            stage="stage_1_input_understanding",
            purpose="Select knowledge and state routes for this incident.",
            inputs=["raw_input", "structured_incident"],
            outputs=["routing_decision", "routes"],
            reason="The incident must be routed before rule, evidence, and dynamic-state grounding.",
        ),
    ]

    tools.append(
        ToolRoute(
            tool_id="4A_rule_filter",
            stage="stage_2_constrained_evidence_reasoning",
            purpose="Retrieve matching rules and SOP-like constraints.",
            inputs=["structured_incident"],
            outputs=["rule_matches"],
            reason="Selected because the online demo always needs a rule-grounded safety scaffold.",
        )
    )

    tools.append(
        ToolRoute(
            tool_id="4B_evidence_grounding",
            stage="stage_2_constrained_evidence_reasoning",
            purpose="Retrieve GraphRAG-ready evidence chunks for provenance-backed reasoning.",
            inputs=["structured_incident", "rule_matches"],
            outputs=["evidence_results", "evidence_bundles", "citation_audit"],
            required=requires_evidence or "4B_kg_graphrag" in routes,
            reason="Selected when the incident needs evidence support or KG/GraphRAG grounding.",
        )
    )

    tools.append(
        ToolRoute(
            tool_id="4C_dynamic_state_tools",
            stage="stage_2_constrained_evidence_reasoning",
            purpose="Read dynamic state signals such as route, smoke, power, freshness, and confidence.",
            inputs=["structured_incident", "tool_queries"],
            outputs=["tool_results", "dynamic_state_results"],
            required=bool(tool_queries) or "4C_dynamic_tools" in routes,
            reason="Selected when the incident references current field conditions or requires state confirmation.",
        )
    )

    tools.extend(
        [
            ToolRoute(
                tool_id="risk_assessment",
                stage="stage_2_constrained_evidence_reasoning",
                purpose="Summarize risk level, confidence, and decision gate.",
                inputs=["structured_incident", "rule_matches", "evidence_results", "tool_results"],
                outputs=["risk_assessment"],
                reason="Risk and confidence are required before constrained reasoning.",
            ),
            ToolRoute(
                tool_id="llm_primary_agent_brain",
                stage="stage_2_constrained_evidence_reasoning",
                purpose="Produce structured analysis from grounded inputs without bypassing safety gates.",
                inputs=["structured_incident", "rule_matches", "evidence_results", "tool_results", "risk_assessment"],
                outputs=["llm_analysis", "candidate_actions", "blocked_actions", "missing_confirmations"],
                reason="This is the default online reasoning core for the current demo stage.",
            ),
            ToolRoute(
                tool_id="safety_checker",
                stage="stage_2_constrained_evidence_reasoning",
                purpose="Validate candidate and blocked outputs before final briefing.",
                inputs=["agent_output"],
                outputs=["safety_result"],
                reason="Safety checking is a required non-bypassable gate in the research prototype.",
            ),
            ToolRoute(
                tool_id="human_in_the_loop_gate",
                stage="stage_2_constrained_evidence_reasoning",
                purpose="Record whether human confirmation is needed before final briefing.",
                inputs=["safety_result"],
                outputs=["hitl_result"],
                required=human_required,
                reason="Selected for high-risk or uncertain incidents that require human review.",
            ),
            ToolRoute(
                tool_id="response_composer",
                stage="stage_3_natural_language_composition",
                purpose="Convert structured outputs into an auditable briefing.",
                inputs=["agent_output", "safety_result", "hitl_result"],
                outputs=["response_composer_output", "final_response"],
                reason="The final demo output should be readable and audit-friendly.",
            ),
        ]
    )

    if not tool_queries and structured.get("event_type") in {None, "knowledge_query"}:
        tools = [tool for tool in tools if tool.tool_id != "4C_dynamic_state_tools"] + [
            ToolRoute(
                tool_id="4C_dynamic_state_tools",
                stage="stage_2_constrained_evidence_reasoning",
                purpose="Read dynamic state signals when needed.",
                inputs=["structured_incident", "tool_queries"],
                outputs=["tool_results", "dynamic_state_results"],
                required=False,
                reason="Kept optional because no dynamic-state query was detected.",
            )
        ]

    return tools


def _build_skipped_tools(behavior_payload: dict[str, Any]) -> list[dict[str, Any]]:
    structured = _safe_dict(behavior_payload.get("structured_incident"))
    skipped = [
        {
            "tool_id": "visual_perception",
            "reason": "No image or video input is present in the current online demo path.",
            "future_use": "Can be enabled later for smoke/fire visual evidence.",
        },
        {
            "tool_id": "field_actuation",
            "reason": "The prototype only produces research-demo decision-support briefings.",
            "future_use": "Not enabled for this project stage.",
        },
    ]
    if not structured.get("location"):
        skipped.append(
            {
                "tool_id": "building_specific_plan_lookup",
                "reason": "No precise building or floor-plan identifier was available.",
                "future_use": "Can be enabled when building metadata is connected.",
            }
        )
    return skipped


def run_supervisor_agent(raw_text: str, behavior_payload: dict[str, Any]) -> dict[str, Any]:
    """Build a deterministic v1 tool-routing trace for the online demo.

    The supervisor records what should be called and why. It does not replace
    the LLM brain, safety checker, or HITL gate; it makes their orchestration
    explicit for demo and audit purposes.
    """
    behavior_payload = _safe_dict(behavior_payload)
    routing = _safe_dict(behavior_payload.get("routing_decision"))
    structured = _safe_dict(behavior_payload.get("structured_incident"))
    selected_tools = _build_selected_tools(behavior_payload)
    required_inputs = [
        "raw_input",
        "structured_incident",
        "rule_matches",
        "evidence_results",
        "tool_results",
        "risk_assessment",
    ]

    plan = SupervisorPlan(
        ai_stages=_stage_descriptions(),
        selected_tools=selected_tools,
        skipped_tools=_build_skipped_tools(behavior_payload),
        required_inputs=required_inputs,
        routing_summary={
            "raw_input_preview": raw_text[:120],
            "incident_type": structured.get("incident_type") or structured.get("event_type"),
            "risk_level": behavior_payload.get("risk_level") or routing.get("risk_level"),
            "routes": _safe_list(behavior_payload.get("routes")) or _safe_list(routing.get("routes")),
            "requires_evidence": bool(behavior_payload.get("requires_evidence") or routing.get("requires_evidence")),
            "human_confirmation_required": bool(
                behavior_payload.get("human_confirmation_required") or routing.get("requires_human_confirmation")
            ),
            "tool_count": len(selected_tools),
        },
    )
    return plan.to_dict()
