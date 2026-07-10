from __future__ import annotations

from typing import Any

from fire_agent_demo.safe_router.constants import INNOVATION_CLAIMS, ROUTING_POLICY_TABLE, SAFETY_FEATURE_KEYS
from fire_agent_demo.safe_router.evidence_requirement_detection import detect_evidence_requirements
from fire_agent_demo.safe_router.input_consistency_checker import check_and_merge_normalized_input
from fire_agent_demo.safe_router.input_normalization import _observed_signals, _requested_action, normalize_input
from fire_agent_demo.safe_router.llm_input_interpreter import interpret_input_with_llm
from fire_agent_demo.safe_router.module_routing import build_module_routing
from fire_agent_demo.safe_router.risk_tagging import tag_risks
from fire_agent_demo.safe_router.scenario_classification import classify_scenario
from fire_agent_demo.safe_router.schemas import SupervisorPlan
from fire_agent_demo.safe_router.utils import safe_dict, safe_list


def _stage_1_normalized_input(
    raw_text: str,
    behavior_payload: dict[str, Any],
    *,
    input_llm_mode: str = "off",
    semantic_adapter_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    semantic_adapter = safe_dict(semantic_adapter_payload)
    if semantic_adapter:
        input_llm_mode = "off"
    deterministic_normalized = normalize_input(raw_text, behavior_payload)
    llm_interpretation = interpret_input_with_llm(
        raw_text,
        deterministic_normalized,
        mode=input_llm_mode,
    )
    merged = check_and_merge_normalized_input(deterministic_normalized, llm_interpretation)
    if semantic_adapter:
        adapter_merged = safe_dict(semantic_adapter.get("merged_normalized_input"))
        adapter_query = str(adapter_merged.get("query") or semantic_adapter.get("normalized_scenario") or "").strip()
        if adapter_query:
            merged["query"] = adapter_query
            merged["requested_action"] = _requested_action(adapter_query)
            merged["observed_signals"] = _observed_signals(adapter_query, safe_dict(merged.get("structured_incident")))
        merged["semantic_adapter_stage_1"] = semantic_adapter
        merged["llm_input_interpretation"] = safe_dict(semantic_adapter.get("llm_input_interpretation"))
        merged["input_consistency_check"] = safe_dict(semantic_adapter.get("input_consistency_check"))
        merged["merged_normalized_input"] = adapter_merged or safe_dict(semantic_adapter.get("merged_normalized_input"))
        if semantic_adapter.get("rule_signal_profile"):
            merged["rule_signal_profile"] = safe_dict(semantic_adapter.get("rule_signal_profile"))
        if semantic_adapter.get("evidence_signal_profile"):
            merged["evidence_signal_profile"] = safe_dict(semantic_adapter.get("evidence_signal_profile"))
        if semantic_adapter.get("safe_router_signal_profile"):
            merged["safe_router_signal_profile"] = safe_dict(semantic_adapter.get("safe_router_signal_profile"))
        trace = safe_list(merged.get("normalization_trace"))
        merged["normalization_trace"] = list(
            dict.fromkeys(
                trace
                + [
                    "ai_semantic_adapter_stage_1_pre_behavior_completed",
                    "semantic_adapter_query_used_before_safe_router_policy" if adapter_query else "deterministic_query_preserved",
                    "4a_rule_signal_profile_received_from_stage_1",
                    "4b_evidence_signal_profile_received_from_stage_1",
                ]
            )
        )
        summary = dict(safe_dict(merged.get("normalized_summary")))
        summary["semantic_adapter_stage"] = semantic_adapter.get("stage")
        summary["input_confidence"] = safe_dict(semantic_adapter.get("input_confidence")).get("score")
        summary["input_confidence_level"] = safe_dict(semantic_adapter.get("input_confidence")).get("level")
        summary["input_llm_mode"] = semantic_adapter.get("input_llm_mode")
        summary["effective_input_llm_mode"] = semantic_adapter.get("effective_input_llm_mode")
        summary["llm_query_accepted"] = safe_dict(semantic_adapter.get("input_consistency_check")).get("accepted")
        summary["rule_backed_groups"] = safe_dict(semantic_adapter.get("rule_signal_profile")).get("rule_backed_groups", [])
        summary["evidence_backed_groups"] = safe_dict(semantic_adapter.get("evidence_signal_profile")).get("evidence_backed_groups", [])
        merged["normalized_summary"] = summary
    return merged


def extract_incident_features(
    raw_text: str,
    behavior_payload: dict[str, Any],
    *,
    input_llm_mode: str = "off",
    semantic_adapter_payload: dict[str, Any] | None = None,
    runtime_config: Any = None,
) -> dict[str, Any]:
    """ Backward-compatible feature extraction API for legacy imports/tests."""

    normalized = _stage_1_normalized_input(
        raw_text,
        safe_dict(behavior_payload),
        input_llm_mode=input_llm_mode,
        semantic_adapter_payload=semantic_adapter_payload,
    )
    router_input_text = str(normalized.get("query") or raw_text or "")
    classification = classify_scenario(router_input_text, normalized)
    risk_profile = tag_risks(router_input_text, normalized, classification)
    evidence_requirements = detect_evidence_requirements(
        router_input_text,
        risk_profile,
        normalized,
        runtime_config=runtime_config,
    )
    features = dict(evidence_requirements.get("features", {}))
    features["routes"] = normalized.get("routes_from_behavior", [])
    features["tool_query_count"] = int(normalized.get("tool_query_count") or 0)
    return features


def _stage_descriptions() -> list[dict[str, Any]]:
    return [
        {
            "stage_id": "stage_1_input_understanding_and_signal_profiles",
            "name": "SAFE-Router Stage 1: Input Understanding, Confidence Gate, Optional LLM Interpreter, 4A/4B Signal Profiles",
            "purpose": "Normalize raw incident text before deterministic behavior parsing, estimate input confidence, optionally run the input LLM interpreter only when confidence is low and explicitly enabled, check consistency, and attach 4A rule/safety plus 4B evidence signal profiles. This stage has no routing authority.",
            "primary_outputs": [
                "semantic_adapter_stage_1",
                "input_confidence",
                "llm_input_interpretation",
                "input_consistency_check",
                "rule_signal_profile",
                "evidence_signal_profile",
                "merged_normalized_input",
            ],
        },
        {
            "stage_id": "stage_2_scenario_classification",
            "name": "SAFE-Router Stage 2: Scenario Classification",
            "purpose": "Classify the request as concept query, fire incident, rescue context, dynamic-state context, unsupported modality request, or mixed scenario.",
            "primary_outputs": ["scenario_classification", "scenario_type", "classification_reasons"],
        },
        {
            "stage_id": "stage_3_risk_tagging",
            "name": "SAFE-Router Stage 3: Risk Tagging",
            "purpose": "Extract fire-safety risk tags and HITL level from normalized incident fields and scenario class.",
            "primary_outputs": ["risk_profile", "risk_tags", "feature_confidence", "hitl_level"],
        },
        {
            "stage_id": "stage_4_evidence_requirement_detection",
            "name": "SAFE-Router Stage 4: 4A / 4B / 4C Requirement Detection",
            "purpose": "Decide whether rule filtering, GraphRAG evidence, dynamic state, unsupported capability status, and human confirmation are required before reasoning.",
            "primary_outputs": ["evidence_requirements", "evidence_mode", "minimum_required_modules"],
        },
        {
            "stage_id": "stage_5_module_routing",
            "name": "SAFE-Router Stage 5: Deterministic Module Routing",
            "purpose": "Activate required, optional, deferred, and blocked modules using the explicit SAFE-Router policy table and dependency rules.",
            "primary_outputs": ["selected_tools", "dependency_check", "degraded_mode", "routing_decisions"],
        },
    ]


def _build_demo_report_sections(features: dict[str, Any]) -> list[str]:
    sections = [
        "SAFE-Router Stage 1: Input Understanding / Confidence / 4A-4B Signal Profiles",
        "SAFE-Router Stage 2: Scenario Classification",
        "SAFE-Router Stage 3: Risk Tagging",
        "SAFE-Router Stage 4: Evidence and Dynamic-State Requirements",
        "SAFE-Router Stage 5: Module Routing",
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


def run_safe_router(
    raw_text: str,
    behavior_payload: dict[str, Any],
    *,
    input_llm_mode: str = "off",
    semantic_adapter_payload: dict[str, Any] | None = None,
    runtime_config: Any = None,
) -> dict[str, Any]:
    behavior_payload = safe_dict(behavior_payload)
    routing = safe_dict(behavior_payload.get("routing_decision"))

    semantic_adapter = safe_dict(semantic_adapter_payload)
    normalized = _stage_1_normalized_input(
        raw_text,
        behavior_payload,
        input_llm_mode=input_llm_mode,
        semantic_adapter_payload=semantic_adapter,
    )
    router_input_text = str(normalized.get("query") or raw_text or "")
    scenario_classification = classify_scenario(router_input_text, normalized)
    risk_profile = tag_risks(router_input_text, normalized, scenario_classification)
    evidence_requirements = detect_evidence_requirements(
        router_input_text,
        risk_profile,
        normalized,
        runtime_config=runtime_config,
    )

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

    # Pre-execution plan: formal rule/evidence/dynamic outputs are produced
    # AFTER this plan by the execution controller. Stage-1 signal profiles are
    # routing signals only and must not be treated as formal retrieval results.
    required_inputs = [
        "raw_input",
        "semantic_adapter_stage_1",
        "normalized_incident",
        "input_confidence",
        "llm_input_interpretation",
        "input_consistency_check",
        "rule_signal_profile",
        "evidence_signal_profile",
        "merged_normalized_input",
        "scenario_classification",
        "risk_profile",
        "evidence_requirements",
        "structured_incident",
        "routing_decision",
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
            "semantic_adapter_stage": semantic_adapter.get("stage"),
            "input_confidence": safe_dict(semantic_adapter.get("input_confidence")).get("score"),
            "input_confidence_level": safe_dict(semantic_adapter.get("input_confidence")).get("level"),
            "input_llm_mode": semantic_adapter.get("input_llm_mode", input_llm_mode),
            "effective_input_llm_mode": semantic_adapter.get("effective_input_llm_mode", input_llm_mode),
            "llm_query_accepted": safe_dict(normalized.get("input_consistency_check")).get("accepted"),
            "rule_backed_groups": safe_dict(normalized.get("rule_signal_profile")).get("rule_backed_groups", []),
            "evidence_backed_groups": safe_dict(normalized.get("evidence_signal_profile")).get("evidence_backed_groups", []),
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
            "semantic_adapter_stage": semantic_adapter.get("stage"),
            "router_input_preview": router_input_text[:120],
            "input_confidence": safe_dict(semantic_adapter.get("input_confidence")).get("score"),
            "input_confidence_level": safe_dict(semantic_adapter.get("input_confidence")).get("level"),
            "input_llm_mode": semantic_adapter.get("input_llm_mode", input_llm_mode),
            "effective_input_llm_mode": semantic_adapter.get("effective_input_llm_mode", input_llm_mode),
            "llm_query_accepted": safe_dict(normalized.get("input_consistency_check")).get("accepted"),
            "rule_backed_groups": safe_dict(normalized.get("rule_signal_profile")).get("rule_backed_groups", []),
            "evidence_backed_groups": safe_dict(normalized.get("evidence_signal_profile")).get("evidence_backed_groups", []),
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


def run_supervisor_agent(
    raw_text: str,
    behavior_payload: dict[str, Any],
    *,
    input_llm_mode: str = "off",
    semantic_adapter_payload: dict[str, Any] | None = None,
    runtime_config: Any = None,
) -> dict[str, Any]:
    return run_safe_router(
        raw_text,
        behavior_payload,
        input_llm_mode=input_llm_mode,
        semantic_adapter_payload=semantic_adapter_payload,
        runtime_config=runtime_config,
    )
