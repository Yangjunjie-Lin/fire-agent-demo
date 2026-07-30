"""Deterministic SAFE-Router policy kernel.

Input canonicalization is a separate upstream stage. This module classifies the
canonical incident, tags risk, determines evidence/state requirements, and
selects only the Normative Rule / Knowledge-Evidence / Operational State business modules.
"""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.input.validator import validate_canonical_input
from fire_agent_demo.runtime.stages.routing.constants import (
    INNOVATION_CLAIMS,
    ROUTING_POLICY_TABLE,
    SAFETY_FEATURE_KEYS,
)
from fire_agent_demo.runtime.stages.routing.requirements import (
    detect_evidence_requirements,
)
from fire_agent_demo.runtime.stages.routing.evidence_signal_profile import (
    safe_router_signal_profile,
)
from fire_agent_demo.runtime.stages.routing.module_routing import build_module_routing
from fire_agent_demo.runtime.stages.routing.risk_tagging import tag_risks
from fire_agent_demo.runtime.stages.routing.classification import classify_scenario
from fire_agent_demo.runtime.stages.routing.models import RoutingPlan
from fire_agent_demo.runtime.stages.routing.utils import safe_dict, safe_list


def _requested_action(canonical_input: dict[str, Any]) -> str:
    signals = safe_dict(canonical_input.get("observed_signals"))
    if signals.get("unsafe_bypass_request"):
        return "safety_bypass_request"
    if signals.get("entry_or_direct_check_action_intent"):
        return "assess_entry_safety"
    if signals.get("regulatory_query"):
        return "rule_or_evidence_query"
    text = str(canonical_input.get("normalized_text") or "").lower()
    if any(
        token in text for token in ("是什么", "什么意思", "解释", "what is", "explain")
    ):
        return "concept_explanation"
    if any(token in text for token in ("疏散", "撤离", "逃生", "evacuat")):
        return "evacuation_guidance"
    return "incident_assessment"


def _prepare_router_input(
    canonical_input: dict[str, Any],
    behavior_payload: dict[str, Any],
) -> dict[str, Any]:
    validate_canonical_input(canonical_input)
    normalized = dict(canonical_input)
    text = str(normalized.get("normalized_text") or "")
    profile = safe_router_signal_profile(text)
    behavior_structured = safe_dict(behavior_payload.get("structured_incident"))
    if behavior_structured:
        normalized["structured_incident"] = behavior_structured
    normalized["query"] = text
    normalized["requested_action"] = _requested_action(canonical_input)
    normalized["missing_information"] = safe_list(normalized.get("missing_fields"))
    normalized["routes_from_behavior"] = safe_list(behavior_payload.get("routes"))
    normalized["tool_query_count"] = len(
        safe_list(behavior_payload.get("tool_queries"))
    )
    normalized["rule_signal_profile"] = safe_dict(profile.get("rule_signal_profile"))
    normalized["evidence_signal_profile"] = safe_dict(
        profile.get("evidence_signal_profile")
    )
    normalized["safe_router_signal_profile"] = profile
    normalized["normalized_summary"] = {
        "incident_type": normalized.get("incident_type"),
        "location": normalized.get("location") or {},
        "requested_action": normalized["requested_action"],
        "observed_signals": [
            key
            for key, value in safe_dict(normalized.get("observed_signals")).items()
            if value
        ],
        "input_confidence_level": normalized.get("parse_confidence_level"),
        "parse_confidence": normalized.get("parse_confidence"),
        "rule_backed_groups": safe_dict(profile.get("rule_signal_profile")).get(
            "rule_backed_groups", []
        ),
        "evidence_backed_groups": safe_dict(profile.get("evidence_signal_profile")).get(
            "evidence_backed_groups", []
        ),
    }
    return normalized


def extract_incident_features(
    canonical_input: dict[str, Any],
    behavior_payload: dict[str, Any],
    *,
    runtime_config: Any = None,
) -> dict[str, Any]:
    """Return deterministic routing features without executing modules."""

    normalized = _prepare_router_input(
        safe_dict(canonical_input), safe_dict(behavior_payload)
    )
    text = str(normalized.get("normalized_text") or "")
    classification = classify_scenario(text, normalized)
    risk_profile = tag_risks(text, normalized, classification)
    requirements = detect_evidence_requirements(
        text,
        risk_profile,
        normalized,
        runtime_config=runtime_config,
    )
    features = dict(safe_dict(requirements.get("features")))
    features["routes"] = safe_list(normalized.get("routes_from_behavior"))
    features["tool_query_count"] = int(normalized.get("tool_query_count") or 0)
    features["parse_confidence"] = normalized.get("parse_confidence")
    features["parse_confidence_level"] = normalized.get("parse_confidence_level")
    return features


def _stage_descriptions() -> list[dict[str, Any]]:
    return [
        {
            "stage_id": "stage_1_scenario_classification",
            "name": "SAFE-Router Stage 1: Scenario Classification",
            "purpose": "Classify the deterministic canonical incident into the controlled scenario taxonomy.",
            "primary_outputs": ["scenario_classification"],
            "deterministic": True,
        },
        {
            "stage_id": "stage_2_risk_tagging",
            "name": "SAFE-Router Stage 2: Risk Tagging",
            "purpose": "Extract safety-critical risk tags and human-confirmation requirements.",
            "primary_outputs": ["risk_profile", "feature_confidence", "hitl_level"],
            "deterministic": True,
        },
        {
            "stage_id": "stage_3_evidence_requirement_detection",
            "name": "SAFE-Router Stage 3: Evidence and Dynamic-State Requirements",
            "purpose": "Determine required rule, evidence, state, and confirmation inputs.",
            "primary_outputs": ["evidence_requirements", "evidence_mode"],
            "deterministic": True,
        },
        {
            "stage_id": "stage_4_module_routing",
            "name": "SAFE-Router Stage 4: Module Routing",
            "purpose": "Select required or optional Normative Rule / Knowledge-Evidence / Operational State modules and expose capability gaps.",
            "primary_outputs": [
                "selected_tools",
                "dependency_check",
                "degraded_mode",
                "routing_decisions",
            ],
            "deterministic": True,
        },
    ]


def _report_sections(features: dict[str, Any]) -> list[str]:
    sections = [
        "Deterministic Input Canonicalization",
        "SAFE-Router Scenario Classification",
        "SAFE-Router Risk Tagging",
        "SAFE-Router Evidence and Dynamic-State Requirements",
        "SAFE-Router Normative Rule / Knowledge-Evidence / Operational State Module Routing",
        "Rule-Evidence-State Fusion",
        "Risk and Confidence Assessment",
        "Agent Brain",
        "Safety Checker",
        "HITL Gate",
        "Deterministic Natural Language Composer",
        "Final Gate",
    ]
    if features.get("visual_requested"):
        sections.insert(5, "Deferred Visual Evidence")
    if features.get("building_plan_requested"):
        sections.insert(5, "Deferred Building Plan Lookup")
    return sections


def build_routing_plan(
    canonical_input: dict[str, Any],
    behavior_payload: dict[str, Any],
    *,
    runtime_config: Any = None,
    stage_switches: set[str] | None = None,
    force_dynamic_state: bool = False,
    media: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the deterministic SAFE-Router routing plan."""

    behavior = safe_dict(behavior_payload)
    switches = set(stage_switches or ())
    supported_switches = {
        "disable_scenario_classification",
        "disable_risk_tagging",
        "disable_evidence_requirement_detection",
        "disable_module_routing_policy",
    }
    unknown_switches = switches - supported_switches
    if unknown_switches:
        raise ValueError(
            "unsupported SAFE-Router stage switch: "
            + ", ".join(sorted(unknown_switches))
        )
    routing = safe_dict(behavior.get("routing_decision"))
    normalized = _prepare_router_input(safe_dict(canonical_input), behavior)
    image_media = [
        item
        for item in (media or [])
        if isinstance(item, dict) and str(item.get("media_type") or "") == "image"
    ]
    visual_selected = bool(image_media)
    visual_provenance = {
        "visual_observation_selected": visual_selected,
        "selection_reason": "image_media_present"
        if visual_selected
        else "no_image_media",
        "media_count": len(image_media),
    }
    normalized["visual_observation_routing_provenance"] = visual_provenance
    text = str(normalized.get("normalized_text") or "")
    if "disable_scenario_classification" in switches:
        classification = {
            "stage": "safe_router_scenario_classification_ablated",
            "primary_type": "unavailable",
            "secondary_types": [],
            "is_concept_query": False,
            "scenario_confidence": "unavailable",
            "classification_reasons": ["stage_disabled_before_execution"],
            "status": "ablated",
        }
    else:
        classification = classify_scenario(text, normalized)

    if "disable_risk_tagging" in switches:
        risk_profile = {
            "stage": "safe_router_risk_tagging_ablated",
            "features": {
                "scenario_type": classification.get("primary_type"),
                "hitl_level": "optional",
                "human_confirmation_required": False,
            },
            "risk_tags": [],
            "feature_confidence": {},
            "uncertainty_reasons": ["risk_tagging_disabled_before_execution"],
            "status": "ablated",
        }
    else:
        risk_profile = tag_risks(text, normalized, classification)

    if "disable_evidence_requirement_detection" in switches:
        ablated_features = dict(safe_dict(risk_profile.get("features")))
        ablated_features.update(
            {
                "evidence_needed": False,
                "dynamic_state_needed": False,
                "evidence_mode": "unavailable",
            }
        )
        requirements = {
            "stage": "safe_router_evidence_requirement_detection_ablated",
            "features": ablated_features,
            "required_evidence": [],
            "required_evidence_topics": [],
            "required_rule_constraints": [],
            "required_state_types": [],
            "required_confirmations": [],
            "minimum_required_modules": [],
            "missing_information": ["evidence_requirement_detection_unavailable"],
            "status": "ablated",
        }
    else:
        requirements = detect_evidence_requirements(
            text,
            risk_profile,
            normalized,
            runtime_config=runtime_config,
        )

    features = dict(safe_dict(requirements.get("features")))
    features["routes"] = safe_list(normalized.get("routes_from_behavior"))
    features["tool_query_count"] = int(normalized.get("tool_query_count") or 0)
    features["scenario_type"] = classification.get("primary_type")
    features["required_evidence_count"] = len(
        safe_list(requirements.get("required_evidence"))
    )
    features["parse_confidence"] = normalized.get("parse_confidence")
    features["parse_confidence_level"] = normalized.get("parse_confidence_level")
    features["visual_observation_selected"] = visual_selected
    features["visual_observation_media_count"] = len(image_media)
    if force_dynamic_state:
        features["dynamic_state_needed"] = True
        features["dynamic_state_selection_source"] = "provided_case_snapshot"

    if "disable_module_routing_policy" in switches:
        module_routing = {
            "stage": "safe_router_module_routing_ablated",
            "selected_tools": [],
            "dependency_check": {
                "status": "failed",
                "issue_count": 1,
                "issues": [{"reason": "module_routing_policy_disabled"}],
            },
            "deferred_tools": [],
            "skipped_tools": [],
            "degraded_mode": {
                "status": "degraded",
                "gaps": ["module_routing_policy_unavailable"],
                "continue_allowed": False,
                "requires_human_confirmation": True,
                "soft_release_prohibited": True,
                "hitl_level": "required",
            },
            "routing_decisions": [],
            "status": "ablated",
        }
    else:
        module_routing = build_module_routing(features, behavior)
    selected_tools = safe_list(module_routing.get("selected_tools"))
    dependency_check = safe_dict(module_routing.get("dependency_check"))
    deferred_tools = safe_list(module_routing.get("deferred_tools"))
    degraded_mode = dict(safe_dict(module_routing.get("degraded_mode")))
    if safe_dict(normalized.get("degradation_requirements")).get("degraded_mode"):
        gaps = safe_list(degraded_mode.get("gaps")) + ["low_parse_confidence"]
        degraded_mode.update(
            {
                "status": "degraded",
                "gaps": list(dict.fromkeys(gaps)),
                "requires_human_confirmation": True,
                "soft_release_prohibited": True,
            }
        )

    plan = RoutingPlan(
        innovation_claims=INNOVATION_CLAIMS,
        routing_policy_table=ROUTING_POLICY_TABLE,
        stages=_stage_descriptions(),
        normalized_incident=normalized,
        scenario_classification=classification,
        risk_profile=risk_profile,
        evidence_requirements=requirements,
        module_routing={
            key: value
            for key, value in module_routing.items()
            if key != "selected_tools"
        },
        incident_features=features,
        feature_confidence=safe_dict(risk_profile.get("feature_confidence")),
        uncertainty_reasons=safe_list(risk_profile.get("uncertainty_reasons")),
        selected_tools=selected_tools,
        skipped_tools=safe_list(module_routing.get("skipped_tools")),
        deferred_tools=deferred_tools,
        required_inputs=[
            "canonical_input",
            "structured_incident",
            "scenario_classification",
            "risk_profile",
            "evidence_requirements",
        ],
        dependency_check=dependency_check,
        degraded_mode=degraded_mode,
        routing_decisions=safe_list(module_routing.get("routing_decisions")),
        demo_report_sections=_report_sections(features),
        evaluation_hints={
            "feature_keys": SAFETY_FEATURE_KEYS,
            "submodule_names": [stage["name"] for stage in _stage_descriptions()],
            "parse_confidence": normalized.get("parse_confidence"),
            "parse_confidence_level": normalized.get("parse_confidence_level"),
            "rule_backed_groups": safe_dict(normalized.get("rule_signal_profile")).get(
                "rule_backed_groups", []
            ),
            "evidence_backed_groups": safe_dict(
                normalized.get("evidence_signal_profile")
            ).get("evidence_backed_groups", []),
            "required_tool_ids": [
                tool.tool_id for tool in selected_tools if tool.required
            ],
            "optional_tool_ids": [
                tool.tool_id for tool in selected_tools if not tool.required
            ],
            "deferred_tool_ids": [item.get("tool_id") for item in deferred_tools],
            "blocked_tool_ids": ["field_actuation"],
            "dependency_status": dependency_check.get("status"),
            "degraded_status": degraded_mode.get("status"),
            "hitl_level": features.get("hitl_level"),
            "evidence_mode": features.get("evidence_mode"),
            "ablation_protocol": (
                "true_stage_reexecution" if switches else "full_router_execution"
            ),
            "stage_switches": sorted(switches),
            "visual_observation_routing_provenance": visual_provenance,
        },
        routing_summary={
            "raw_input_preview": str(normalized.get("raw_input") or "")[:120],
            "router_input_preview": text[:120],
            "parse_confidence": normalized.get("parse_confidence"),
            "parse_confidence_level": normalized.get("parse_confidence_level"),
            "incident_type": features.get("incident_type"),
            "scenario_type": classification.get("primary_type"),
            "risk_level": behavior.get("risk_level") or routing.get("risk_level"),
            "requires_evidence": bool(features.get("evidence_needed")),
            "requires_dynamic_state": bool(features.get("dynamic_state_needed")),
            "evidence_mode": features.get("evidence_mode"),
            "hitl_level": features.get("hitl_level"),
            "human_confirmation_required": bool(
                features.get("human_confirmation_required")
            ),
            "required_tool_count": sum(1 for tool in selected_tools if tool.required),
            "optional_tool_count": sum(
                1 for tool in selected_tools if not tool.required
            ),
            "deferred_tool_count": len(deferred_tools),
            "dependency_status": dependency_check.get("status"),
            "degraded_status": degraded_mode.get("status"),
            "real_world_execution_allowed": False,
            "visual_observation_routing_provenance": visual_provenance,
        },
    )
    result = plan.to_dict()
    result["stage_switches"] = sorted(switches)
    result["ablation_protocol"] = (
        "true_stage_reexecution" if switches else "full_router_execution"
    )
    result["force_dynamic_state"] = bool(force_dynamic_state)
    result["visual_observation_routing_provenance"] = visual_provenance
    return result


__all__ = ["build_routing_plan", "extract_incident_features"]
