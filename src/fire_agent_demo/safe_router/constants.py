from __future__ import annotations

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

INNOVATION_CLAIMS: list[dict[str, Any]] = [
    {
        "claim_id": "I1_input_normalization",
        "claim": "Raw emergency language is normalized into a bounded incident representation without inventing facts.",
        "implementation_fields": ["normalized_incident", "normalization_trace", "missing_information"],
    },
    {
        "claim_id": "I2_scenario_classification",
        "claim": "The router separates concept queries, fire incidents, rescue contexts, dynamic-state contexts, and unsupported modality requests before retrieval.",
        "implementation_fields": ["scenario_classification", "incident_features.scenario_type"],
    },
    {
        "claim_id": "I3_risk_tagging",
        "claim": "Emergency input is converted into fire-safety-critical risk tags rather than generic user intents.",
        "implementation_fields": ["risk_profile", "incident_features", "feature_confidence"],
    },
    {
        "claim_id": "I4_evidence_requirement_detection",
        "claim": "The router decides which evidence and dynamic-state inputs are required before downstream reasoning.",
        "implementation_fields": ["evidence_requirements", "degraded_mode", "required_inputs"],
    },
    {
        "claim_id": "I5_module_routing",
        "claim": "Tool activation is governed by an explicit fire-safety policy table instead of unconstrained LLM tool choice.",
        "implementation_fields": ["routing_policy_table", "routing_decisions", "selected_tools.policy_ids"],
    },
]

ROUTING_POLICY_TABLE: list[dict[str, Any]] = [
    {
        "policy_id": "P0_INPUT_NORMALIZATION_FIRST",
        "trigger_features": ["any_incident"],
        "required_tools": ["input_parser", "query_router"],
        "activation_mode": "required",
        "deferred_tools": [],
        "safety_level": "core",
        "rationale": "All downstream modules depend on normalized incident fields and explicit routing features.",
        "safe_router_submodule": "Input Normalization",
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
        "safe_router_submodule": "Module Routing",
        "paper_inspiration": ["Agent-SafetyBench", "R-Judge"],
    },
    {
        "policy_id": "P2_EVIDENCE_FOR_STRICT_FIRE_RISK_OR_RULE_QUERY",
        "trigger_features": ["evidence_needed", "fire_detected", "hazardous_material_risk"],
        "required_tools": ["4B_evidence_grounding"],
        "activation_mode": "required_if_strict_evidence",
        "deferred_tools": [],
        "safety_level": "high",
        "rationale": "Strict evidence needs, high-risk fire, people-risk fire, and hazardous-material contexts require GraphRAG evidence.",
        "safe_router_submodule": "Evidence Requirement Detection",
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
        "safe_router_submodule": "Evidence Requirement Detection",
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
        "rationale": "Critical life-safety, blocked-route, hazardous-material, or bypassing contexts require HITL; lower-risk contexts can be recommended or optional.",
        "safe_router_submodule": "Risk Tagging",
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
        "safe_router_submodule": "Module Routing",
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
        "safe_router_submodule": "Module Routing",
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
