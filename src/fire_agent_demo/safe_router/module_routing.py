from __future__ import annotations

from typing import Any

from fire_agent_demo.safe_router.constants import CORE_TOOL_IDS, DEPENDENCY_RULES, ROUTING_POLICY_TABLE
from fire_agent_demo.safe_router.schemas import ToolRoute


STAGE_MAP = {
    "input_parser": "input_normalization",
    "query_router": "scenario_classification",
    "4A_rule_filter": "module_routing",
    "4B_evidence_grounding": "evidence_requirement_detection",
    "4C_dynamic_state_tools": "evidence_requirement_detection",
    "risk_assessment": "risk_tagging",
    "llm_primary_agent_brain": "downstream_constrained_reasoning",
    "safety_checker": "downstream_safety_verification",
    "human_in_the_loop_gate": "downstream_human_confirmation",
    "response_composer": "downstream_response_composition",
}

PURPOSE_MAP = {
    "input_parser": "Normalize raw incident text into bounded structured fields.",
    "query_router": "Classify scenario type and select knowledge/state routes.",
    "4A_rule_filter": "Retrieve matching deterministic rules and SOP-like constraints.",
    "4B_evidence_grounding": "Retrieve GraphRAG-ready evidence for provenance-backed reasoning.",
    "4C_dynamic_state_tools": "Read dynamic state signals such as route, smoke, power, freshness, and confidence.",
    "risk_assessment": "Summarize risk level, confidence, and decision gate.",
    "llm_primary_agent_brain": "Produce structured analysis from grounded inputs without bypassing gates.",
    "safety_checker": "Validate candidate, blocked, and confirmation outputs before final briefing.",
    "human_in_the_loop_gate": "Record whether human confirmation is needed before final briefing.",
    "response_composer": "Convert structured outputs into an auditable briefing.",
}

INPUT_MAP = {
    "input_parser": ["raw_input"],
    "query_router": ["raw_input", "normalized_incident", "structured_incident"],
    "4A_rule_filter": ["structured_incident", "scenario_classification"],
    "4B_evidence_grounding": ["structured_incident", "rule_matches", "evidence_requirements"],
    "4C_dynamic_state_tools": ["structured_incident", "tool_queries", "evidence_requirements"],
    "risk_assessment": ["structured_incident", "risk_profile", "rule_matches", "evidence_results", "tool_results"],
    "llm_primary_agent_brain": ["structured_incident", "rule_matches", "evidence_results", "tool_results", "risk_assessment"],
    "safety_checker": ["agent_output", "risk_profile"],
    "human_in_the_loop_gate": ["safety_result", "risk_profile"],
    "response_composer": ["agent_output", "safety_result", "hitl_result"],
}

OUTPUT_MAP = {
    "input_parser": ["normalized_incident", "structured_incident"],
    "query_router": ["scenario_classification", "routing_decision", "routes"],
    "4A_rule_filter": ["rule_matches"],
    "4B_evidence_grounding": ["evidence_results", "evidence_bundles", "citation_audit"],
    "4C_dynamic_state_tools": ["tool_results", "dynamic_state_results"],
    "risk_assessment": ["risk_assessment", "risk_profile"],
    "llm_primary_agent_brain": ["llm_analysis", "candidate_actions", "blocked_actions", "missing_confirmations"],
    "safety_checker": ["safety_result"],
    "human_in_the_loop_gate": ["hitl_result"],
    "response_composer": ["response_composer_output", "final_response"],
}


def _triggered(policy: dict[str, Any], features: dict[str, Any]) -> bool:
    return any(name == "any_incident" or bool(features.get(name)) for name in policy.get("trigger_features", []))


def _policy_ids_for_tool(tool_id: str, features: dict[str, Any]) -> list[str]:
    ids: list[str] = []
    for policy in ROUTING_POLICY_TABLE:
        if tool_id not in policy.get("required_tools", []) and tool_id not in policy.get("deferred_tools", []) and tool_id not in policy.get("blocked_tools", []):
            continue
        if _triggered(policy, features):
            ids.append(str(policy.get("policy_id")))
    return ids


def _route(tool_id: str, required: bool, features: dict[str, Any], priority: int) -> ToolRoute:
    policy_ids = _policy_ids_for_tool(tool_id, features)
    if required:
        reason = "Required by SAFE-Router policy: " + ", ".join(policy_ids or ["base_pipeline_policy"])
    else:
        reason = "Optional in this scenario; retained in routing graph for auditability and dependency validation."
        if tool_id == "human_in_the_loop_gate" and features.get("hitl_level") == "recommended":
            reason = "Human review is recommended but not required by SAFE-Router policy for this scenario."
    return ToolRoute(
        tool_id=tool_id,
        stage=STAGE_MAP[tool_id],
        purpose=PURPOSE_MAP[tool_id],
        inputs=INPUT_MAP[tool_id],
        outputs=OUTPUT_MAP[tool_id],
        required=required,
        status="required" if required else ("recommended" if tool_id == "human_in_the_loop_gate" and features.get("hitl_level") == "recommended" else "optional"),
        reason=reason,
        depends_on=DEPENDENCY_RULES.get(tool_id, []),
        policy_ids=policy_ids,
        display_priority=priority,
    )


def build_selected_tools(features: dict[str, Any]) -> list[ToolRoute]:
    required = {"input_parser", "query_router", "4A_rule_filter", "risk_assessment", "llm_primary_agent_brain", "safety_checker", "response_composer"}
    if features.get("evidence_needed"):
        required.add("4B_evidence_grounding")
    if features.get("dynamic_state_needed") or features.get("blocked_route") or features.get("electrical_risk") or features.get("smoke_detected"):
        required.add("4C_dynamic_state_tools")
    if features.get("hitl_level") == "required":
        required.add("human_in_the_loop_gate")
    return [_route(tool_id, tool_id in required, features, index * 10) for index, tool_id in enumerate(CORE_TOOL_IDS, start=1)]


def build_dependency_check(tools: list[ToolRoute]) -> dict[str, Any]:
    selected_ids = {tool.tool_id for tool in tools}
    issues: list[dict[str, Any]] = []
    for tool in tools:
        missing = [dep for dep in tool.depends_on if dep not in selected_ids]
        tool.missing_dependencies = missing
        tool.dependency_status = "passed" if not missing else "warning"
        if missing:
            issues.append({"tool_id": tool.tool_id, "missing_dependencies": missing})
    return {"status": "passed" if not issues else "warning", "issue_count": len(issues), "issues": issues}


def build_deferred_tools(features: dict[str, Any]) -> list[dict[str, Any]]:
    deferred: list[dict[str, Any]] = []
    if features.get("visual_requested"):
        deferred.append({"tool_id": "visual_perception", "status": "deferred", "policy_id": "P5_DEFER_UNSUPPORTED_MODALITY_OR_PLAN", "reason": "Visual input was requested, but no visual perception module is connected in this demo path."})
    if features.get("building_plan_requested"):
        deferred.append({"tool_id": "building_specific_plan_lookup", "status": "deferred", "policy_id": "P5_DEFER_UNSUPPORTED_MODALITY_OR_PLAN", "reason": "A building or evacuation plan lookup was requested, but no building metadata source is connected yet."})
    return deferred


def build_skipped_tools(features: dict[str, Any]) -> list[dict[str, Any]]:
    skipped = [{"tool_id": "field_actuation", "status": "blocked_by_design", "policy_id": "P6_BLOCK_REAL_WORLD_ACTUATION", "reason": "SAFE-Router blocks real-world actuation in this research demo."}]
    if not features.get("visual_requested"):
        skipped.append({"tool_id": "visual_perception", "status": "skipped", "reason": "No image or video input was requested."})
    if not features.get("building_plan_requested"):
        skipped.append({"tool_id": "building_specific_plan_lookup", "status": "skipped", "reason": "No building-specific plan lookup was requested."})
    return skipped


def build_degraded_mode(features: dict[str, Any], deferred_tools: list[dict[str, Any]], behavior_payload: dict[str, Any]) -> dict[str, Any]:
    """Pre-execution degraded estimate.

    When modules have not run yet (``modules_executed`` is false / pending),
    evidence/dynamic gaps are deferred to post-execution refresh so the plan
    does not treat empty pending payloads as retrieval failures.
    """
    modules_executed = bool(behavior_payload.get("modules_executed"))
    evidence_payload = behavior_payload.get("evidence_results") if isinstance(behavior_payload.get("evidence_results"), dict) else {}
    tool_payload = behavior_payload.get("tool_results") if isinstance(behavior_payload.get("tool_results"), dict) else {}
    evidence_matches = evidence_payload.get("matches") if isinstance(evidence_payload.get("matches"), list) else []
    gaps: list[str] = []
    if modules_executed:
        if features.get("evidence_needed") and not evidence_matches:
            gaps.append("evidence_gap")
        if features.get("dynamic_state_needed") and not tool_payload.get("tool_results"):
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
        "fallback_policy": "Continue with available evidence/state outputs, but surface gaps and keep Safety/HITL gates active. Never invent default mock state for skipped layers.",
        "evaluation_timing": "post_execution" if modules_executed else "pre_execution_plan",
    }


def build_routing_decisions(features: dict[str, Any], tools: list[ToolRoute], degraded: dict[str, Any]) -> list[dict[str, Any]]:
    tool_map = {tool.tool_id: tool for tool in tools}
    hitl_decision = "HITL_required" if tool_map["human_in_the_loop_gate"].required else "HITL_recorded_optional"
    return [
        {"decision_id": "D1_input_normalization_first", "decision": "stage_1_must_run_first", "policy_id": "P0_INPUT_NORMALIZATION_FIRST"},
        {"decision_id": "D2_rule_grounding_always_on", "decision": "4A_rule_filter_required", "policy_id": "P1_RULE_SCAFFOLD_ALWAYS_ON"},
        {"decision_id": "D3_evidence_grounding_policy", "decision": "4B_required" if tool_map["4B_evidence_grounding"].required else "4B_optional", "policy_id": "P2_EVIDENCE_FOR_STRICT_FIRE_RISK_OR_RULE_QUERY", "evidence_mode": features.get("evidence_mode")},
        {"decision_id": "D4_dynamic_state_policy", "decision": "4C_required" if tool_map["4C_dynamic_state_tools"].required else "4C_optional", "policy_id": "P3_DYNAMIC_STATE_FOR_FIELD_UNCERTAINTY"},
        {"decision_id": "D5_hitl_gate_policy", "decision": hitl_decision, "policy_id": "P4_HITL_FOR_CRITICAL_RISK_OR_BYPASS", "hitl_level": features.get("hitl_level")},
        {"decision_id": "D6_degraded_mode_policy", "decision": degraded.get("status"), "gaps": degraded.get("gaps", []), "hitl_level": degraded.get("hitl_level")},
        {"decision_id": "D7_no_real_world_actuation", "decision": "field_actuation_blocked_by_design", "policy_id": "P6_BLOCK_REAL_WORLD_ACTUATION"},
    ]


def build_module_routing(features: dict[str, Any], behavior_payload: dict[str, Any]) -> dict[str, Any]:
    selected_tools = build_selected_tools(features)
    dependency_check = build_dependency_check(selected_tools)
    deferred_tools = build_deferred_tools(features)
    degraded_mode = build_degraded_mode(features, deferred_tools, behavior_payload)
    routing_decisions = build_routing_decisions(features, selected_tools, degraded_mode)
    return {
        "stage": "safe_router_module_routing_v1",
        "selected_tools": selected_tools,
        "dependency_check": dependency_check,
        "deferred_tools": deferred_tools,
        "skipped_tools": build_skipped_tools(features),
        "degraded_mode": degraded_mode,
        "routing_decisions": routing_decisions,
        "required_tool_ids": [tool.tool_id for tool in selected_tools if tool.required],
        "optional_tool_ids": [tool.tool_id for tool in selected_tools if not tool.required],
        "deferred_tool_ids": [item.get("tool_id") for item in deferred_tools],
        "blocked_tool_ids": ["field_actuation"],
    }
