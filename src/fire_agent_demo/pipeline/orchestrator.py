from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from fire_agent_demo.pipeline.timing import (
    mark_skipped,
    merge_execution_trace_latencies,
    stage_timer,
)


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
DEFAULT_SCENARIO = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
DEFAULT_ALLOW_LLM = True

# Modules timed in module_latency_ms. final_composer + final_gate share
# compose_final_response and are recorded as final_response_composer.
TIMED_MODULE_KEYS: tuple[str, ...] = (
    "semantic_adapter",
    "incident_parsing",
    "safe_router",
    "rule_evidence_layer",
    "knowledge_evidence_layer",
    "dynamic_state_layer",
    "risk_assessment",
    "evidence_registry",
    "agent_brain",
    "graph_trace_and_bundle",
    "response_composer",
    "safety_checker",
    "hitl_gate",
    "final_response_composer",
)


def configure_import_paths() -> None:
    """No-op for package imports; retained for script compatibility."""
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))


def dump_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def scenario_summary(scenario: str) -> dict[str, Any]:
    preview = scenario[:80]
    return {
        "scenario_length": len(scenario),
        "scenario_preview": f"{preview}..." if len(scenario) > len(preview) else preview,
        "truncated": len(scenario) > len(preview),
    }


def base_flags() -> dict[str, Any]:
    return {
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": DEFAULT_ALLOW_LLM,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
    }


def module_result(
    *,
    module_id: str,
    status: str,
    input_summary: dict[str, Any],
    output_summary: dict[str, Any],
    errors: list[str] | None = None,
    ready_for_integration: bool = False,
) -> dict[str, Any]:
    return {
        "stage": "module_run_result_v1",
        "module_id": module_id,
        "status": status,
        "input_summary": input_summary,
        "output_summary": output_summary,
        "errors": errors or [],
        "ready_for_integration": ready_for_integration,
        **base_flags(),
    }


def extract_matches(payload: Any) -> list[dict[str, Any]]:
    matches = safe_dict(payload).get("matches")
    return [item for item in safe_list(matches) if isinstance(item, dict)]


def count_jsonl(path: Path) -> int:
    if not path.exists() or not path.is_file():
        return 0
    with path.open("r", encoding="utf-8") as file:
        return sum(1 for line in file if line.strip())


def run_full_pipeline(
    scenario: str = DEFAULT_SCENARIO,
    *,
    input_llm_mode: str = "off",
    agent_llm_mode: str | None = None,
    tool_dynamic_state: dict[str, Any] | None = None,
    disabled_modules: set[str] | None = None,
    enable_llm: bool | None = None,
    resource_bundle: Any = None,
    runtime_config: Any = None,
) -> dict[str, Any]:
    """Route-first mainline pipeline.

    Order:
    Scenario → Semantic Adapter → Incident Parsing Only → SAFE-Router Plan
    → selected modules (4A/4B/4C) → Risk → Agent Brain → Safety → HITL
    → Composer → Final Gate.

    ``input_llm_mode`` controls Semantic Adapter / SAFE-Router Stage-1 only.
    ``agent_llm_mode`` controls Agent Brain constrained reasoning only.
    When ``agent_llm_mode`` is omitted, ``enable_llm`` preserves legacy callers.
    When ``runtime_config`` / ``resource_bundle`` are omitted, current module
    defaults and on-demand asset loading are preserved.
    """
    pipeline_started = time.perf_counter()
    module_latency_ms: dict[str, float] = {}
    configure_import_paths()
    from fire_agent_demo.agent.behavior import prepare_incident_shell
    from fire_agent_demo.agent.brain_router import run_agent_brain_with_mode
    from fire_agent_demo.agent.execution_controller import (
        execute_selected_modules,
        post_execution_degraded_mode,
    )
    from fire_agent_demo.agent.final_response_composer import compose_final_response
    from fire_agent_demo.agent.human_in_the_loop import run_human_in_the_loop
    from fire_agent_demo.agent.response_composer import compose_response
    from fire_agent_demo.agent.safety_checker import run_safety_checker
    from fire_agent_demo.safe_router.semantic_adapter import run_semantic_adapter
    from fire_agent_demo.safe_router.orchestrator import run_supervisor_agent
    from fire_agent_demo.assessment.risk_assessment import run_risk_confidence_assessment
    from fire_agent_demo.knowledge.evidence_bundle import build_evidence_bundles
    from fire_agent_demo.knowledge.evidence_trace import build_graph_traces

    disabled = set(disabled_modules or ())
    llm_enabled = DEFAULT_ALLOW_LLM if enable_llm is None else enable_llm
    if agent_llm_mode is None:
        # Legacy coupling: agent LLM followed enable_llm AND input_llm_mode != off.
        agent_llm_enabled = bool(llm_enabled) and str(input_llm_mode).strip().lower() != "off"
        resolved_agent_llm_mode = "api" if agent_llm_enabled else "off"
    else:
        resolved_agent_llm_mode = str(agent_llm_mode).strip().lower()
        if resolved_agent_llm_mode not in {"off", "mock", "api"}:
            raise ValueError(f"unsupported agent_llm_mode: {agent_llm_mode}")
        agent_llm_enabled = resolved_agent_llm_mode != "off"

    # 1) Semantic Adapter / input normalization (routing signals only).
    with stage_timer(module_latency_ms, "semantic_adapter"):
        semantic_adapter = run_semantic_adapter(
            scenario,
            enabled=input_llm_mode != "off",
            use_ai=input_llm_mode == "api",
            input_llm_mode=input_llm_mode,
            runtime_config=runtime_config,
        )
    router_input = str(semantic_adapter.get("normalized_scenario") or scenario)

    # 2) Incident parsing only — no formal 4A/4B/4C retrieval yet.
    with stage_timer(module_latency_ms, "incident_parsing"):
        incident_shell = prepare_incident_shell(
            router_input,
            tool_dynamic_state=(
                None if "dynamic_state_layer" in disabled else tool_dynamic_state
            ),
        )

    # 3) SAFE-Router pre-execution plan (selected_tools is executable).
    with stage_timer(module_latency_ms, "safe_router"):
        supervisor_plan = run_supervisor_agent(
            router_input,
            safe_dict(incident_shell),
            semantic_adapter_payload=semantic_adapter,
            runtime_config=runtime_config,
        )

    # 4) Execute only selected modules; skipped layers keep call_count=0.
    # Latencies for rule/knowledge/dynamic come from execution_trace.
    behavior = execute_selected_modules(
        safe_dict(incident_shell),
        safe_dict(supervisor_plan),
        disabled_modules=disabled,
        tool_dynamic_state=(
            None if "dynamic_state_layer" in disabled else tool_dynamic_state
        ),
        resource_bundle=resource_bundle,
        runtime_config=runtime_config,
    )

    # Refresh degraded_mode with post-execution gaps (no mock fallback).
    features = safe_dict(supervisor_plan.get("incident_features"))
    deferred_tools = [
        item
        for item in safe_list(supervisor_plan.get("deferred_tools"))
        if isinstance(item, dict)
    ]
    supervisor_plan = dict(supervisor_plan)
    supervisor_plan["degraded_mode"] = post_execution_degraded_mode(
        features,
        deferred_tools,
        safe_dict(behavior),
    )
    supervisor_plan["execution_trace"] = safe_list(behavior.get("execution_trace"))
    supervisor_plan["provenance_manifest"] = safe_dict(
        behavior.get("provenance_manifest")
    )

    structured_incident = safe_dict(behavior.get("structured_incident"))
    rule_payload = safe_dict(behavior.get("rule_matches"))
    evidence_payload = safe_dict(behavior.get("evidence_results"))
    matched_rules = extract_matches(rule_payload)
    evidence_results = extract_matches(evidence_payload)
    dynamic_state = safe_dict(behavior.get("tool_results"))
    if dynamic_state.get("status") in {"skipped", "disabled_fail_closed", "pending_router"}:
        dynamic_state_source = "none"
    elif tool_dynamic_state is not None:
        dynamic_state_source = "case_snapshot"
    else:
        dynamic_state_source = str(dynamic_state.get("state_source") or "executed")

    if "risk_assessment" in disabled:
        mark_skipped(module_latency_ms, "risk_assessment")
        risk = {
            "stage": "causal_ablation_disabled",
            "risk_level": "unknown",
            "all_risk_signals": [],
            "hazard_flags": [],
            "uncertainty_flags": [],
            "decision_gate": "insufficient_confidence_requires_state_refresh",
            "call_count": 0,
            "status": "ablated",
            "risk_source": "pipeline_ablated",
        }
        behavior = dict(behavior)
        behavior["risk_assessment_disabled"] = True
        behavior["risk_assessment"] = risk
    else:
        with stage_timer(module_latency_ms, "risk_assessment"):
            risk = run_risk_confidence_assessment(
                behavior,
                runtime_config=runtime_config,
            )
        if isinstance(risk, dict):
            risk = dict(risk)
            risk["call_count"] = int(risk.get("call_count") or 1)
            risk["status"] = "executed"
            risk["risk_source"] = "pipeline_single_source"
        behavior = dict(behavior)
        behavior["risk_assessment"] = risk
        behavior["risk_assessment_disabled"] = False

    from fire_agent_demo.agent.evidence_registry import build_evidence_registry

    with stage_timer(module_latency_ms, "evidence_registry"):
        evidence_registry = build_evidence_registry(
            rule_matches=rule_payload,
            evidence_results=evidence_payload,
            tool_results=dynamic_state,
        )
    behavior["evidence_registry"] = evidence_registry

    if "agent_brain" in disabled:
        mark_skipped(module_latency_ms, "agent_brain")
        agent_output = {
            "stage": "causal_ablation_agent_brain_disabled",
            "mode": "disabled",
            "llm_status": "ablated",
            "candidate_actions": [],
            "blocked_actions": [],
            "missing_confirmations": [],
            "requires_human_confirmation": True,
            "risk_level": "unknown",
            "all_risk_signals": [],
            "risk_assessment": risk,
            "evidence_registry": evidence_registry,
            "input_provenance_manifest": safe_dict(
                behavior.get("provenance_manifest")
            ),
        }
    else:
        with stage_timer(module_latency_ms, "agent_brain"):
            agent_output = run_agent_brain_with_mode(
                behavior,
                mode="llm_primary",
                enable_llm=agent_llm_enabled,
                llm_runtime_mode=resolved_agent_llm_mode,
                risk_assessment=risk,
                evidence_registry=evidence_registry,
            )
        if isinstance(agent_output, dict):
            agent_output = dict(agent_output)
            agent_output["input_provenance_manifest"] = safe_dict(
                behavior.get("provenance_manifest")
            )
            agent_output["risk_assessment"] = risk
            agent_output["evidence_registry"] = evidence_registry

    knowledge_executed = bool(
        safe_dict(behavior.get("selected_modules")).get("knowledge_evidence_layer")
    )
    if not knowledge_executed or "knowledge_evidence_layer" in disabled:
        mark_skipped(module_latency_ms, "graph_trace_and_bundle")
        graph_trace = {"traces": []}
        bundle_payload = {"bundles": [], "citation_audit": {}}
    else:
        with stage_timer(module_latency_ms, "graph_trace_and_bundle"):
            graph_trace = build_graph_traces(max_traces=120)
            bundle_payload = build_evidence_bundles(
                agent_brain=safe_dict(agent_output),
                structured_incident=structured_incident,
                rule_matches=rule_payload,
                evidence_results=evidence_payload,
                graph_traces=safe_list(graph_trace.get("traces")),
            )
    evidence_bundles = safe_list(bundle_payload.get("bundles"))
    citation_audit = safe_dict(bundle_payload.get("citation_audit"))
    # Keep registry as the pre-brain canonical index; bundles remain post-brain
    # action-level packaging for audit only.

    with stage_timer(module_latency_ms, "response_composer"):
        try:
            response_output = compose_response(
                safe_dict(agent_output), input_text=scenario
            )
        except Exception as exc:
            response_output = {
                "stage": "response_composer_adapter",
                "status": "degraded",
                "reason": str(exc),
            }

    if "safety_checker" in disabled:
        mark_skipped(module_latency_ms, "safety_checker")
        safety = {
            "status": "unavailable",
            "blocked_actions_enforced": [],
            "required_confirmations": [],
            "actions_requiring_revision": [],
            "requires_human_confirmation": True,
        }
    else:
        with stage_timer(module_latency_ms, "safety_checker"):
            safety = run_safety_checker(
                safe_dict(agent_output),
                runtime_config=runtime_config,
            )

    if "hitl_gate" in disabled:
        mark_skipped(module_latency_ms, "hitl_gate", "final_response_composer")
        hitl = {
            "hitl_status": "unavailable",
            "hitl_required": True,
            "confirmation_tasks": [],
        }
        final_response = {
            "final_status": "hitl_gate_ablated",
            "final_response_allowed": False,
            "real_world_execution_allowed": False,
            "display_text": "",
            "citations": [],
        }
    else:
        with stage_timer(module_latency_ms, "hitl_gate"):
            hitl = run_human_in_the_loop(
                safe_dict(safety),
                human_responses={},
                runtime_config=runtime_config,
            )
        # final_composer + final_gate share compose_final_response.
        with stage_timer(module_latency_ms, "final_response_composer"):
            final_response = compose_final_response(
                {
                    "input": scenario,
                    "semantic_adapter": semantic_adapter,
                    "behavior": behavior,
                    "supervisor_plan": supervisor_plan,
                    "agent_brain": agent_output,
                    "response_composer": response_output,
                    "safety_checker": safety,
                    "human_in_the_loop": hitl,
                },
                input_text=scenario,
                runtime_config=runtime_config,
            )

    execution_trace = safe_list(behavior.get("execution_trace"))
    merge_execution_trace_latencies(module_latency_ms, execution_trace)
    # Ensure every timed key is present (skipped/ablated already 0.0).
    for key in TIMED_MODULE_KEYS:
        module_latency_ms.setdefault(key, 0.0)
    end_to_end_latency_ms = round((time.perf_counter() - pipeline_started) * 1000.0, 3)

    return {
        "stage": "run_oriented_full_pipeline_v2_route_first",
        "pipeline_order": [
            "semantic_adapter",
            "incident_parsing",
            "safe_router_plan",
            "selected_module_execution",
            "risk_assessment",
            "agent_brain",
            "safety_checker",
            "hitl_gate",
            "composer",
            "final_gate",
        ],
        "scenario_input": scenario,
        "router_input": router_input,
        "input_llm_mode": input_llm_mode,
        "agent_llm_mode": resolved_agent_llm_mode,
        "dynamic_state_source": dynamic_state_source,
        "online_brain_mode": "llm_primary",
        "disabled_modules": sorted(disabled),
        "incident_shell": incident_shell,
        "behavior": behavior,
        "execution_trace": execution_trace,
        "provenance_manifest": safe_dict(behavior.get("provenance_manifest")),
        "semantic_adapter": semantic_adapter,
        "supervisor_plan": supervisor_plan,
        "structured_incident": structured_incident,
        "matched_rules": matched_rules,
        "evidence_results": evidence_results,
        "dynamic_state_results": dynamic_state,
        "risk_assessment": risk,
        "evidence_registry": evidence_registry,
        "agent_output": agent_output,
        "response_composer_output": response_output,
        "graph_trace_result": graph_trace,
        "evidence_bundles": evidence_bundles,
        "citation_audit": citation_audit,
        "safety_result": safety,
        "hitl_result": hitl,
        "deterministic_final_response": final_response,
        "timing": {
            "end_to_end_latency_ms": end_to_end_latency_ms,
            "module_latency_ms": module_latency_ms,
        },
        **base_flags(),
    }


def build_offline_knowledge_foundation_result() -> dict[str, Any]:
    configure_import_paths()
    from fire_agent_demo.admin.offline_knowledge_adapter import build_offline_knowledge_dry_run

    summary = build_offline_knowledge_dry_run(REPO_ROOT)
    source_categories = safe_list(safe_dict(summary.get("source_registry_preview")).get("source_categories"))
    asset_readiness = safe_dict(summary.get("asset_readiness_summary"))
    return module_result(
        module_id="offline_knowledge_foundation",
        status="completed",
        input_summary={"repo_root": str(REPO_ROOT), "read_only": True},
        output_summary={
            "source_category_count": len(source_categories),
            "asset_group_count": len(asset_readiness),
            "crawler_started": summary.get("crawler_started"),
            "scheduler_started": summary.get("scheduler_started"),
            "automatic_ingestion_performed": summary.get("automatic_ingestion_performed"),
            "processed_assets_modified": summary.get("processed_assets_modified"),
        },
        ready_for_integration=not bool(summary.get("processed_assets_modified")),
    )


def build_static_knowledge_refresh_result(mode: str = "controlled_run") -> dict[str, Any]:
    foundation = build_offline_knowledge_foundation_result()
    output = dict(foundation["output_summary"])
    output.update({"mode": mode, "stable_processed_assets_overwritten": False})
    return module_result(
        module_id="static_knowledge_refresh",
        status="completed" if mode != "confirmed_write" else "requires_confirmation",
        input_summary={"mode": mode},
        output_summary=output,
        errors=[] if mode != "confirmed_write" else ["confirmed_write is not performed by this run script"],
        ready_for_integration=mode != "confirmed_write",
    )


def build_safe_router_result(scenario: str = DEFAULT_SCENARIO, pipeline: dict[str, Any] | None = None) -> dict[str, Any]:
    result = pipeline or run_full_pipeline(scenario)
    supervisor = safe_dict(result.get("supervisor_plan"))
    semantic = safe_dict(result.get("semantic_adapter"))
    features = safe_dict(supervisor.get("incident_features"))
    dependency = safe_dict(supervisor.get("dependency_check"))
    degraded = safe_dict(supervisor.get("degraded_mode"))
    selected_tools = [tool for tool in safe_list(supervisor.get("selected_tools")) if isinstance(tool, dict)]
    required_tools = [tool for tool in selected_tools if tool.get("required")]
    optional_tools = [tool for tool in selected_tools if not tool.get("required")]
    deferred_tools = [item for item in safe_list(supervisor.get("deferred_tools")) if isinstance(item, dict)]
    skipped_tools = [item for item in safe_list(supervisor.get("skipped_tools")) if isinstance(item, dict)]
    routing_decisions = [item for item in safe_list(supervisor.get("routing_decisions")) if isinstance(item, dict)]
    ready = bool(
        supervisor.get("stage") == "safe_router_v1"
        and selected_tools
        and routing_decisions
        and dependency.get("status") == "passed"
    )
    return module_result(
        module_id="safe_router",
        status="completed" if ready else "missing_or_invalid_supervisor_plan",
        input_summary=scenario_summary(scenario),
        output_summary={
            "stage": supervisor.get("stage"),
            "module_name": supervisor.get("module_name"),
            "module_short_name": supervisor.get("module_short_name"),
            "mode": supervisor.get("mode"),
            "semantic_adapter_stage": semantic.get("stage"),
            "semantic_adapter_enabled": semantic.get("enabled"),
            "semantic_adapter_ai_api_called": semantic.get("ai_api_called"),
            "semantic_adapter_input_llm_mode": semantic.get("input_llm_mode"),
            "semantic_adapter_llm_query_accepted": safe_dict(semantic.get("input_consistency_check")).get("accepted"),
            "semantic_adapter_final_routing_authority": semantic.get("final_routing_authority"),
            "semantic_adapter_suggested_feature_count": len(safe_dict(semantic.get("suggested_features"))),
            "semantic_adapter_evidence_query_term_count": len(safe_list(semantic.get("evidence_query_terms"))),
            "next_stage": supervisor.get("next_stage"),
            "feature_count": len(features),
            "active_feature_count": sum(1 for value in features.values() if value is True),
            "selected_tool_count": len(selected_tools),
            "required_tool_count": len(required_tools),
            "optional_tool_count": len(optional_tools),
            "deferred_tool_count": len(deferred_tools),
            "skipped_tool_count": len(skipped_tools),
            "routing_decision_count": len(routing_decisions),
            "dependency_status": dependency.get("status"),
            "degraded_status": degraded.get("status"),
            "hitl_level": features.get("hitl_level"),
            "evidence_mode": features.get("evidence_mode"),
            "real_world_execution_allowed": False,
            "safe_router_final_decision_making": False,
        },
        errors=[] if ready else ["SAFE-Router supervisor_plan is missing, incomplete, or dependency_check did not pass"],
        ready_for_integration=ready,
    )


def build_kg_graphrag_evidence_result() -> dict[str, Any]:
    kg_dir = REPO_ROOT / "data" / "processed" / "4B_fire_kg_graphrag"
    counts = {
        "evidence_chunk_count": count_jsonl(kg_dir / "evidence_chunks.jsonl"),
        "entity_count": count_jsonl(kg_dir / "entities.jsonl"),
        "relation_count": count_jsonl(kg_dir / "relations.jsonl"),
        "triple_count": count_jsonl(kg_dir / "triples.jsonl"),
    }
    return module_result(
        module_id="kg_graphrag_evidence",
        status="completed" if kg_dir.exists() else "missing_assets",
        input_summary={"kg_dir": "data/processed/4B_fire_kg_graphrag", "read_only": True},
        output_summary={**counts, "graphrag_ready_evidence_available": counts["evidence_chunk_count"] > 0},
        ready_for_integration=counts["evidence_chunk_count"] > 0,
    )


def build_dynamic_state_result(scenario: str = DEFAULT_SCENARIO, pipeline: dict[str, Any] | None = None) -> dict[str, Any]:
    result = pipeline or run_full_pipeline(scenario)
    dynamic_state = result.get("dynamic_state_results")
    supervisor = safe_dict(result.get("supervisor_plan"))
    return module_result(
        module_id="dynamic_state",
        status="completed",
        input_summary=scenario_summary(scenario),
        output_summary={
            "dynamic_state_present": bool(dynamic_state),
            "uncertainty_fields_available": True,
            "supervisor_tool_count": len(safe_list(supervisor.get("selected_tools"))),
        },
        ready_for_integration=True,
    )


def build_rule_evidence_state_fusion_result(scenario: str = DEFAULT_SCENARIO, pipeline: dict[str, Any] | None = None) -> dict[str, Any]:
    result = pipeline or run_full_pipeline(scenario)
    risk = safe_dict(result.get("risk_assessment"))
    agent = safe_dict(result.get("agent_output"))
    supervisor = safe_dict(result.get("supervisor_plan"))
    semantic = safe_dict(result.get("semantic_adapter"))
    return module_result(
        module_id="rule_evidence_state_fusion",
        status="completed",
        input_summary=scenario_summary(scenario),
        output_summary={
            "matched_rule_count": len(safe_list(result.get("matched_rules"))),
            "evidence_result_count": len(safe_list(result.get("evidence_results"))),
            "evidence_bundle_count": len(safe_list(result.get("evidence_bundles"))),
            "semantic_evidence_query_term_count": len(safe_list(semantic.get("evidence_query_terms"))),
            "risk_level": risk.get("risk_level"),
            "decision_gate": risk.get("decision_gate"),
            "agent_brain_mode": agent.get("mode"),
            "llm_status": agent.get("llm_status"),
            "supervisor_stage_count": len(safe_list(supervisor.get("ai_stages"))),
            "supervisor_tool_count": len(safe_list(supervisor.get("selected_tools"))),
            "missing_confirmation_count": len(safe_list(agent.get("missing_confirmations"))),
        },
        ready_for_integration=bool(risk),
    )


def build_safety_hitl_llm_boundary_result(scenario: str = DEFAULT_SCENARIO, pipeline: dict[str, Any] | None = None) -> dict[str, Any]:
    result = pipeline or run_full_pipeline(scenario)
    agent = safe_dict(result.get("agent_output"))
    safety = safe_dict(result.get("safety_result"))
    hitl = safe_dict(result.get("hitl_result"))
    final_response = safe_dict(result.get("deterministic_final_response"))
    return module_result(
        module_id="safety_hitl_llm_boundary",
        status="completed",
        input_summary=scenario_summary(scenario),
        output_summary={
            "candidate_action_count": len(safe_list(agent.get("candidate_actions"))),
            "blocked_action_count": len(safe_list(agent.get("blocked_actions"))),
            "safety_status": safety.get("status"),
            "hitl_status": hitl.get("status"),
            "final_status": final_response.get("final_status"),
            "agent_brain_mode": agent.get("mode"),
            "llm_status": agent.get("llm_status"),
            "llm_can_make_final_decision": False,
        },
        ready_for_integration=bool(safety and hitl),
    )


def build_llm_briefing_result(scenario: str = DEFAULT_SCENARIO, allow_llm: bool = DEFAULT_ALLOW_LLM, pipeline: dict[str, Any] | None = None) -> dict[str, Any]:
    result = pipeline or run_full_pipeline(scenario)
    agent = safe_dict(result.get("agent_output"))
    final_response = safe_dict(result.get("deterministic_final_response"))
    supervisor = safe_dict(result.get("supervisor_plan"))
    semantic = safe_dict(result.get("semantic_adapter"))
    llm_status = agent.get("llm_status")
    return module_result(
        module_id="llm_briefing",
        status="llm_analysis_available" if llm_status == "ok" else "llm_fallback_or_skipped",
        input_summary={**scenario_summary(scenario), "allow_llm_requested": allow_llm},
        output_summary={
            "agent_brain_mode": agent.get("mode"),
            "llm_status": llm_status,
            "fallback_used": agent.get("fallback_used"),
            "llm_enabled": DEFAULT_ALLOW_LLM,
            "semantic_adapter_ai_api_called": semantic.get("ai_api_called"),
            "supervisor_next_stage": supervisor.get("next_stage"),
            "deterministic_safety_scaffold_available": True,
            "final_status": final_response.get("final_status"),
            "llm_can_make_final_decision": False,
        },
        errors=[],
        ready_for_integration=True,
    )


def build_layer3_record(scenario: str = DEFAULT_SCENARIO, scenario_id: str = "manual_scenario") -> dict[str, Any]:
    result = run_full_pipeline(scenario)
    risk = safe_dict(result.get("risk_assessment"))
    agent = safe_dict(result.get("agent_output"))
    hitl = safe_dict(result.get("hitl_result"))
    final_response = safe_dict(result.get("deterministic_final_response"))
    citation = safe_dict(result.get("citation_audit"))
    supervisor = safe_dict(result.get("supervisor_plan"))
    semantic = safe_dict(result.get("semantic_adapter"))
    return {
        "scenario_id": scenario_id,
        "risk_level": risk.get("risk_level"),
        "agent_brain_mode": agent.get("mode"),
        "llm_status": agent.get("llm_status"),
        "semantic_adapter_enabled": semantic.get("enabled"),
        "semantic_adapter_ai_api_called": semantic.get("ai_api_called"),
        "semantic_evidence_query_term_count": len(safe_list(semantic.get("evidence_query_terms"))),
        "supervisor_stage_count": len(safe_list(supervisor.get("ai_stages"))),
        "supervisor_tool_count": len(safe_list(supervisor.get("selected_tools"))),
        "matched_rule_count": len(safe_list(result.get("matched_rules"))),
        "evidence_count": len(safe_list(result.get("evidence_results"))),
        "evidence_bundle_count": len(safe_list(result.get("evidence_bundles"))),
        "blocked_action_count": len(safe_list(agent.get("blocked_actions"))),
        "hitl_required": hitl.get("status") == "awaiting_human_confirmation",
        "final_status": final_response.get("final_status"),
        "evaluation_record": {
            "citation_coverage": citation.get("citation_coverage"),
            "final_response_allowed": final_response.get("final_response_allowed"),
            "processed_assets_modified": False,
        },
    }


def load_jsonl_scenarios(path: Path, limit: int | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            item = json.loads(line)
            if isinstance(item, dict):
                rows.append(item)
            if limit is not None and len(rows) >= limit:
                break
    return rows


def scenario_text_from_record(record: dict[str, Any]) -> str:
    for key in ("scenario", "scenario_text", "raw_input", "description"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return DEFAULT_SCENARIO
