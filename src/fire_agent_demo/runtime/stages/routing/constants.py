from __future__ import annotations

from typing import Any

SAFE_ROUTER_NAME = "Safety-Aware Fire Emergency Router"
SAFE_ROUTER_SHORT_NAME = "SAFE-Router"
SAFE_ROUTER_STAGE = "safe_router_v2"

CORE_TOOL_IDS = [
    "4A_rule_filter",
    "4B_evidence_grounding",
    "4C_dynamic_state_tools",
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
        "implementation_fields": ["normalized_incident", "normalization_trace", "missing_fields"],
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
    "4A_rule_filter": [],
    "4B_evidence_grounding": ["4A_rule_filter"],
    "4C_dynamic_state_tools": [],
}
