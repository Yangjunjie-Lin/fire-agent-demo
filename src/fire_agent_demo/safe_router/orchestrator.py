from __future__ import annotations

from typing import Any

from fire_agent_demo.safe_router.constants import INNOVATION_CLAIMS, ROUTING_POLICY_TABLE, SAFETY_FEATURE_KEYS
from fire_agent_demo.safe_router.evidence_requirement_detection import detect_evidence_requirements
from fire_agent_demo.safe_router.input_normalization import normalize_input
from fire_agent_demo.safe_router.module_routing import build_module_routing
from fire_agent_demo.safe_router.risk_tagging import tag_risks
from fire_agent_demo.safe_router.scenario_classification import classify_scenario
from fire_agent_demo.safe_router.schemas import SupervisorPlan
from fire_agent_demo.safe_router.utils import safe_dict, safe_list


def extract_incident_features(raw_text: str, behavior_payload: dict[str, Any]) -> dict[str, Any]:
    """Backward-compatible feature extraction API for legacy imports/tests."""

    normalized = normalize_input(raw_text, safe_dict(behavior_payload))
    classification = classify_scenario(raw_text, normalized)
    risk_profile = tag_risks(raw_text, normalized, classification)
    evidence_requirements = detect_evidence_requirements(raw_text, risk_profile, normalized)
    features = dict(evidence_requirements.get("features", {}))
    features["routes"] = normalized.get("routes_from_behavior", [])
    features["tool_query_count"] = int(normalized.get("tool_query_count") or 0)
    return features


def _stage_descriptions() -> list[dict[str, Any]]:
    return [
        {
            "stage_id": "stage_1_input_normalization",
            "name": "Input Normalization",
            "purpose": "Convert raw natural-language incident text into bounded normalized incident fields without inventing facts.",
            "primary_outputs": ["normalized_incident", "missing_information", "normalization_trace"],
        },
        {
            "stage_id": "stage_2_scenario_classification",
            "name": "Scenario Classification",
            "purpose": "Classify the request as concept query, fire incident, rescue context, dynamic-state context, unsupported modality request, or mixed scenario.",
            "primary_outputs": ["scenario_classification", "scenario_type", "classification_reasons"],
        },
        {
            "stage_id": "stage_3_risk_tagging",
            "name": "Risk Tagging",
            "purpose": "Extract fire-safety risk tags and HITL level from normalized incident fields and scenario class.",
            "primary_outputs": ["risk_profile", "risk_tags", "feature_confidence", "hitl_level"],
        },
        {
            "stage_id": "stage_4_evidence_requirement_detection",
            "name": "Evidence Requirement Detection",
            "purpose": "Decide whether rules, GraphRAG evidence, dynamic state, unsupported capability status, and human confirmation are required before reasoning.",
            "primary_outputs": ["evidence_requirements", "evidence_mode", "minimum_required_modules"],
        },
        {
            "stage_id": "stage_5_module_routing",
            "name": "Module Routing",
            "purpose": "Activate required, optional, deferred, and blocked modules using the explicit SAFE-Router policy table and dependency rules.",
            "primary_outputs": ["selected_tools", "dependency_check", "degraded_mode", "routing_decisions"],
        },
    ]


def _build_demo_report_sections(features: dict[str, Any]) -> list[str]:
    sections = [
        "Input Normalization",
        "Scenario Classification",
        "Risk Tagging",
        "Evidence Requirement Detection",
        "SAFE-Router Module Routing",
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
        sections.insert(7, "Deferred Visual Evidence")
    if features.get("building_plan_requested"):
        sections.insert(8, "Deferred Building Plan Lookup")
    return sections


def run_safe_router(raw_text: str, behavior_payload: dict[str, Any]) -> dict[str, Any]:
    behavior_payload = safe_dict(behavior_payload)
    routing = safe_dict(behavior_payload.get("routing_decision"))

    normalized = normalize_input(raw_text, behavior_payload)
    scenario_classification = classify_scenario(raw_text, normalized)
    risk_profile = tag_risks(raw_text, normalized, scenario_classification)
    evidence_requirements = detect_evidence_requirements(raw_text, risk_profile, normalized)

    features = dict(evidence_requirements.get("features", {}))
    features["routes"] = normalized.get("routes_from_behavior", [])
    features["tool_query_count"] = int(normalized.get("tool_query_count") or 0)
    features["scenario_type"] = scenario_classification.get("primary_type")
    features["required_evidence_count"] = len(safe_list(evidence_requirements.get("required_evidence")))

    module_routing = build_module_routing(features, behavior_payload)
    selected_tools = safe_list(module_routing.get("selected_tools"))
    dependency_check = safe_dict(module_routing.get("dependency_check"))
    deferred_tools = safe_list(module_routing.get("deferred_tools"))
    degraded_mode = safe_dict(module_routing.get("degraded_mode"))

    required_inputs = [
        "raw_input",
        "normalized_incident",
        "scenario_classification",
        "risk_profile",
        "evidence_requirements",
        "structured_incident",
        "routing_decision",
        "rule_matches",
        "evidence_results",
        "tool_results",
        "risk_assessment",
    ]

    plan = SupervisorPlan(
        innovation_claims=INNOVATION_CLAIMS,
        routing_policy_table=ROUTING_POLICY_TABLE,
        ai_stages=_stage_descriptions(),
        normalized_incident=normalized,
        scenario_classification=scenario_classification,
        risk_profile=risk_profile,
        evidence_requirements=evidence_requirements,
        module_routing={key: value for key, value in module_routing.items() if key not in {"selected_tools"}},
        incident_features=features,
        feature_confidence=safe_dict(risk_profile.get("feature_confidence")),
        uncertainty_reasons=safe_list(risk_profile.get("uncertainty_reasons")),
        selected_tools=selected_tools,
        skipped_tools=safe_list(module_routing.get("skipped_tools")),
        deferred_tools=deferred_tools,
        required_inputs=required_inputs,
        dependency_check=dependency_check,
        degraded_mode=degraded_mode,
        routing_decisions=safe_list(module_routing.get("routing_decisions")),
        demo_report_sections=_build_demo_report_sections(features),
        evaluation_hints={
            "feature_keys": SAFETY_FEATURE_KEYS,
            "submodule_names": [stage["name"] for stage in _stage_descriptions()],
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
            "raw_input_preview": (raw_text or "")[:120],
            "incident_type": features.get("incident_type"),
            "scenario_type": scenario_classification.get("primary_type"),
            "risk_level": behavior_payload.get("risk_level") or routing.get("risk_level"),
            "routes": features.get("routes"),
            "requires_evidence": bool(features.get("evidence_needed")),
            "requires_dynamic_state": bool(features.get("dynamic_state_needed")),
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
