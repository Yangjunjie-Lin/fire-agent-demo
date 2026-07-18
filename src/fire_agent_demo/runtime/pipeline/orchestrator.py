"""Pure business pipeline for the single-LLM-boundary architecture."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Callable

from fire_agent_demo.runtime.pipeline.timing import (
    mark_skipped,
    merge_execution_trace_latencies,
    stage_timer,
)
from fire_agent_demo.runtime.contracts.stage_registry import CANONICAL_PIPELINE_ORDER_V1


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
DEFAULT_SCENARIO = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"

TIMED_MODULE_KEYS: tuple[str, ...] = (
    "input_canonicalizer",
    "incident_parsing",
    "safe_router",
    "module_execution",
    "rule_evidence_layer",
    "knowledge_evidence_layer",
    "dynamic_state_layer",
    "risk_assessment",
    "evidence_registry",
    "agent_brain",
    "escp_candidate_generation",
    "escp_plan_scoring",
    "escp_verification",
    "escp_revision",
    "escp_merge",
    "graph_trace_and_bundle",
    "safety_checker",
    "hitl_gate",
    "deterministic_composer",
    "final_gate",
)


def configure_import_paths() -> None:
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
    return [
        item
        for item in safe_list(safe_dict(payload).get("matches"))
        if isinstance(item, dict)
    ]


def count_jsonl(path: Path) -> int:
    if not path.is_file():
        return 0
    with path.open("r", encoding="utf-8") as file:
        return sum(1 for line in file if line.strip())


def run_full_pipeline(
    scenario: str = DEFAULT_SCENARIO,
    *,
    agent_brain_mode: str = "deterministic",
    output_language: str = "zh-CN",
    tool_dynamic_state: dict[str, Any] | None = None,
    disabled_modules: set[str] | None = None,
    resource_bundle: Any = None,
    runtime_config: Any = None,
    execution_context: Any = None,
    cancellation_token: Any = None,
    stage_reporter: Callable[[str, str, dict[str, Any] | None], None] | None = None,
    stage_timeout_seconds: dict[str, float] | None = None,
    escp_disabled_components: set[str] | None = None,
    feature_switches: set[str] | None = None,
    experiment_seed: int | None = None,
) -> dict[str, Any]:
    """Run the deterministic pipeline with one optional Agent Brain model call."""

    pipeline_started = time.perf_counter()
    module_latency_ms: dict[str, float] = {}
    disabled = set(disabled_modules or ())
    switches = set(feature_switches or ()) | set(escp_disabled_components or ())
    if execution_context is not None:
        cancellation_token = cancellation_token or getattr(
            execution_context, "cancellation_token", None
        )
        stage_reporter = stage_reporter or getattr(
            execution_context, "stage_reporter", None
        )
    timeouts = dict(stage_timeout_seconds or {})

    def _timer(name: str, *, report_name: str | None = None):
        timeout_key = {
            "selected_module_execution": "module_execution",
            "deterministic_composer": "composer",
        }.get(report_name or "", report_name or name)
        return stage_timer(
            module_latency_ms,
            name,
            cancellation_token=cancellation_token,
            stage_reporter=stage_reporter,
            timeout_seconds=timeouts.get(timeout_key),
            report_name=report_name,
        )

    def _report(stage: str, status: str, metadata: dict[str, Any] | None = None) -> None:
        if stage_reporter is not None:
            stage_reporter(stage, status, metadata)

    from fire_agent_demo.runtime.stages.input.incident_shell import prepare_incident_shell
    from fire_agent_demo.runtime.stages.decision.agent_brain.runtime import run_agent_brain_with_mode
    from fire_agent_demo.runtime.stages.context.fusion.evidence_registry import build_evidence_registry
    from fire_agent_demo.runtime.stages.context.execution import (
        execute_selected_modules,
        post_execution_degraded_mode,
    )
    from fire_agent_demo.runtime.stages.safety.hitl.service import run_human_in_the_loop
    from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker
    from fire_agent_demo.runtime.stages.risk.service import (
        run_risk_confidence_assessment,
    )
    from fire_agent_demo.runtime.stages.output.composer import build_composition_result
    from fire_agent_demo.runtime.stages.output.final_gate import apply_final_gate
    from fire_agent_demo.runtime.stages.input import canonicalize_input
    from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_bundle import build_evidence_bundles
    from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_trace import build_graph_traces
    from fire_agent_demo.runtime.stages.routing import build_routing_plan

    parse_threshold = 0.78
    if runtime_config is not None:
        parse_threshold = float(
            runtime_config.safe_router.parse_confidence_degraded_threshold
        )

    with _timer("input_canonicalizer"):
        canonical_input = canonicalize_input(
            scenario,
            degraded_confidence_threshold=parse_threshold,
        )

    with _timer("incident_parsing"):
        incident_shell = prepare_incident_shell(
            canonical_input,
            tool_dynamic_state=(
                None if "dynamic_state_layer" in disabled else tool_dynamic_state
            ),
        )

    with _timer("safe_router"):
        routing_plan = build_routing_plan(
            canonical_input,
            safe_dict(incident_shell),
            runtime_config=runtime_config,
            force_dynamic_state=tool_dynamic_state is not None,
        )

    with _timer("module_execution", report_name="selected_module_execution"):
        behavior = execute_selected_modules(
            safe_dict(incident_shell),
            safe_dict(routing_plan),
            disabled_modules=disabled,
            tool_dynamic_state=(
                None if "dynamic_state_layer" in disabled else tool_dynamic_state
            ),
            resource_bundle=resource_bundle,
            runtime_config=runtime_config,
            feature_switches=switches,
        )

    features = safe_dict(routing_plan.get("incident_features"))
    deferred_tools = [
        item
        for item in safe_list(routing_plan.get("deferred_tools"))
        if isinstance(item, dict)
    ]
    routing_plan = dict(routing_plan)
    refreshed_degraded = post_execution_degraded_mode(
        features,
        deferred_tools,
        safe_dict(behavior),
    )
    pre_degraded = safe_dict(routing_plan.get("degraded_mode"))
    if pre_degraded.get("soft_release_prohibited"):
        refreshed_degraded = dict(refreshed_degraded)
        refreshed_degraded["status"] = "degraded"
        refreshed_degraded["gaps"] = list(
            dict.fromkeys(
                safe_list(refreshed_degraded.get("gaps"))
                + safe_list(pre_degraded.get("gaps"))
            )
        )
        refreshed_degraded["requires_human_confirmation"] = True
        refreshed_degraded["soft_release_prohibited"] = True
    routing_plan["degraded_mode"] = refreshed_degraded
    routing_plan["execution_trace"] = safe_list(behavior.get("execution_trace"))
    routing_plan["provenance_manifest"] = safe_dict(
        behavior.get("provenance_manifest")
    )

    structured_incident = safe_dict(behavior.get("structured_incident"))
    rule_payload = safe_dict(behavior.get("rule_matches"))
    evidence_payload = safe_dict(behavior.get("evidence_results"))
    matched_rules = extract_matches(rule_payload)
    evidence_results = extract_matches(evidence_payload)
    dynamic_state = safe_dict(behavior.get("tool_results"))
    if dynamic_state.get("status") in {
        "skipped",
        "disabled_fail_closed",
        "pending_router",
    }:
        dynamic_state_source = "none"
    elif tool_dynamic_state is not None:
        dynamic_state_source = "case_snapshot"
    else:
        dynamic_state_source = str(dynamic_state.get("state_source") or "executed")

    # Fuse only the selected 4A/4B/4C outputs before deterministic risk and
    # Agent Brain execution. Skipped layers contribute explicit empty payloads,
    # never default evidence or mock state.
    with _timer("evidence_registry"):
        evidence_registry = build_evidence_registry(
            rule_matches=rule_payload,
            evidence_results=evidence_payload,
            tool_results=dynamic_state,
            incident=structured_incident,
        )
    behavior = dict(behavior)
    behavior["evidence_registry"] = evidence_registry

    if "risk_assessment" in disabled:
        mark_skipped(module_latency_ms, "risk_assessment")
        _report("risk_assessment", "skipped", {"reason": "causal_ablation"})
        risk = {
            "stage": "causal_ablation_disabled",
            "risk_level": "unknown",
            "confidence_score": 0.0,
            "all_risk_signals": [],
            "hazard_flags": [],
            "uncertainty_flags": ["risk_assessment_unavailable"],
            "decision_gate": "insufficient_confidence_requires_state_refresh",
            "call_count": 0,
            "status": "ablated",
            "risk_source": "pipeline_ablated",
        }
    else:
        with _timer("risk_assessment"):
            risk = run_risk_confidence_assessment(
                behavior,
                runtime_config=runtime_config,
            )
        risk = dict(safe_dict(risk))
        risk.update(
            {
                "call_count": int(risk.get("call_count") or 1),
                "status": "executed",
                "risk_source": "pipeline_single_source",
            }
        )
    behavior["risk_assessment"] = risk
    behavior["risk_assessment_disabled"] = "risk_assessment" in disabled

    if "agent_brain" in disabled:
        mark_skipped(module_latency_ms, "agent_brain")
        _report("agent_brain", "skipped", {"reason": "causal_ablation"})
        agent_output = {
            "stage": "causal_ablation_agent_brain_disabled",
            "mode": "disabled",
            "agent_brain_mode": agent_brain_mode,
            "llm_status": "ablated",
            "fallback_used": True,
            "candidate_actions": [],
            "blocked_actions": [],
            "missing_confirmations": [],
            "requires_human_confirmation": True,
            "risk_level": "unknown",
            "risk_assessment": risk,
            "evidence_registry": evidence_registry,
            "action_catalog": [],
            "decision_envelope": {
                "incident": structured_incident,
                "risk_assessment": risk,
                "routing_plan": routing_plan,
                "evidence_registry": evidence_registry,
                "dynamic_state": {},
                "action_catalog": [],
                "mandatory_actions": [],
                "forbidden_action_ids": [],
                "mandatory_blocked_actions": [],
                "mandatory_confirmation_ids": [],
                "allowed_rule_ids": list(evidence_registry.get("rule_ids", [])),
                "allowed_evidence_ids": list(
                    evidence_registry.get("evidence_ids", [])
                ),
                "allowed_state_ids": list(evidence_registry.get("state_ids", [])),
            },
            "decision_context_source": "rule_evidence_state_fusion",
            "planning_authority": "escp",
            "next_stage": "escp",
        }
    else:
        with _timer("agent_brain"):
            agent_output = run_agent_brain_with_mode(
                behavior,
                agent_brain_mode=agent_brain_mode,
                risk_assessment=risk,
                evidence_registry=evidence_registry,
                runtime_config=runtime_config,
            )
        if safe_dict(agent_output).get("fallback_used"):
            _report(
                "agent_brain",
                "fallback",
                {"reason": safe_dict(agent_output).get("llm_error_reason")},
            )
    agent_output = dict(safe_dict(agent_output))
    agent_output["input_provenance_manifest"] = safe_dict(
        behavior.get("provenance_manifest")
    )
    agent_output["risk_assessment"] = risk
    agent_output["evidence_registry"] = evidence_registry

    # ESCP is a deterministic proof/plan layer inside the existing single
    # control path. It never changes risk, HITL, or final-gate authority.
    try:
        from fire_agent_demo.runtime.stages.decision.escp import run_escp
        from fire_agent_demo.runtime.stages.decision.escp.merger import merge_escp_result

        with _timer("escp_verification"):
            escp_result = run_escp(
                incident=structured_incident,
                risk_assessment=risk,
                agent_output=agent_output,
                evidence_registry=evidence_registry,
                disabled_components=escp_disabled_components,
            )
        from fire_agent_demo.runtime.stages.decision.escp.retrieval_controller import RetrievalExecutionController
        from fire_agent_demo.runtime.stages.decision.escp.retrieval_levels import execute_retrieval_level
        from fire_agent_demo.runtime.stages.context.tools.tool_runner import run_tools

        adaptive_evidence_payload = evidence_payload
        adaptive_dynamic_state = dynamic_state

        def _refresh_backend(refresh_incident: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
            return run_tools(
                refresh_incident,
                dynamic_state=tool_dynamic_state,
                dynamic_state_backend=("in_memory" if tool_dynamic_state is not None else str(dynamic_state.get("dynamic_state_backend") or "mock")),
                now=context.get("now"),
                feature_switches=switches,
            )

        def _adaptive_retrieve(level: str, missing_topics: list[str], conflict_ids: list[str]) -> dict[str, Any]:
            nonlocal adaptive_evidence_payload, adaptive_dynamic_state
            execution = execute_retrieval_level(
                level, structured_incident, missing_topics, conflict_ids,
                resource_bundle,
                getattr(runtime_config, "retrieval", runtime_config),
                {
                    "previous_evidence_ids": evidence_registry.get("evidence_ids", []),
                    "previous_tool_results": adaptive_dynamic_state,
                    "rules": evidence_registry.get("rules", []),
                    "conflicts": evidence_registry.get("conflicts", []),
                    "feature_switches": sorted(switches),
                    "refresh_fn": _refresh_backend,
                },
            )
            if level == "R4":
                refreshed_tools = safe_dict(safe_dict(execution.get("state_refresh_results")).get("tool_results"))
                if refreshed_tools:
                    adaptive_dynamic_state = refreshed_tools
                adaptive_evidence_payload = adaptive_evidence_payload
            else:
                adaptive_evidence_payload = safe_dict(execution.get("retrieval_results"))
            refreshed = build_evidence_registry(
                rule_matches=rule_payload,
                evidence_results=adaptive_evidence_payload,
                tool_results=adaptive_dynamic_state,
                incident=structured_incident,
            )
            retrieval_payload = safe_dict(execution.get("retrieval_results"))
            if retrieval_payload.get("conflict_query_plans"):
                refreshed["conflict_query_plans"] = safe_list(retrieval_payload.get("conflict_query_plans"))
                refreshed["conflict_resolutions"] = safe_list(retrieval_payload.get("conflict_resolutions"))
            return {**execution, "evidence_registry": refreshed, "retriever_type": f"adaptive_{level}"}

        def _adaptive_replan(registry: dict[str, Any]) -> dict[str, Any]:
            return run_escp(
                incident=structured_incident,
                risk_assessment=risk,
                agent_output=agent_output,
                evidence_registry=registry,
                disabled_components=escp_disabled_components,
            )

        def _adaptive_state_refresh() -> dict[str, Any]:
            return _adaptive_retrieve("R4", [], [])

        if safe_dict(escp_result.get("verification_result")).get("plan_valid"):
            adaptive_result = {
                "registry": evidence_registry,
                "plan_result": escp_result,
                "rounds": [],
                "stopped_reason": "initial_plan_verified",
                "fail_closed": False,
            }
        else:
            adaptive_result = RetrievalExecutionController().execute(
                initial_policy=safe_dict(escp_result.get("retrieval_policy")),
                initial_registry=evidence_registry,
                retrieve=_adaptive_retrieve,
                replan=_adaptive_replan,
                refresh_state=(None if "no_state_refresh" in switches else _adaptive_state_refresh),
                disabled="no_adaptive_retrieval" in set(escp_disabled_components or ()),
            )
        if adaptive_result.get("rounds"):
            evidence_registry = safe_dict(adaptive_result.get("registry")) or evidence_registry
            behavior["evidence_registry"] = evidence_registry
            agent_output["evidence_registry"] = evidence_registry
            dynamic_state = adaptive_dynamic_state
            behavior["tool_results"] = dynamic_state
            evidence_payload = adaptive_evidence_payload
            evidence_results = extract_matches(evidence_payload)
            if isinstance(adaptive_result.get("plan_result"), dict):
                escp_result = adaptive_result["plan_result"]
            escp_result["adaptive_retrieval"] = {
                "rounds": adaptive_result["rounds"],
                "stopped_reason": adaptive_result.get("stopped_reason"),
                "fail_closed": adaptive_result.get("fail_closed", False),
                "executed": True,
            }
        agent_output = merge_escp_result(agent_output, escp_result)
    except Exception as exc:
        # No partial acceptance: ESCP failure becomes an explicit fail-closed
        # verifier result and forces deterministic human confirmation.
        escp_result = {
            "schema_version": "escp-agent-decision-v1",
            "candidate_plans": [],
            "selected_plan_id": None,
            "selected_actions": [],
            "proof_carrying_supports": [],
            "unresolved_uncertainties": [
                {"uncertainty_type": "escp_failure", "description": type(exc).__name__, "authoritative": True}
            ],
            "evidence_gaps": [],
            "state_conflicts": [],
            "required_confirmations": [],
            "verification_result": {
                "plan_valid": False,
                "schema_valid": False,
                "verifier_decision": "reject",
                "requires_human_confirmation": True,
                "real_world_execution_allowed": False,
            },
            "revision_count": 0,
            "retrieval_policy": {
                "retrieval_level": "R0",
                "reason": "escp_exception_fail_closed",
                "llm_controlled": False,
                "executed": False,
            },
            "real_world_execution_allowed": False,
            "next_stage": "safety_checker",
        }
        agent_output = dict(agent_output)
        agent_output["upstream_candidate_actions"] = safe_list(agent_output.get("candidate_actions"))
        agent_output["escp_selected_actions"] = []
        agent_output["candidate_actions"] = []
        agent_output["escp_decision"] = escp_result
        agent_output["escp_fail_closed"] = True
        agent_output["requires_human_confirmation"] = True

    knowledge_executed = bool(
        safe_dict(behavior.get("selected_modules")).get(
            "knowledge_evidence_layer"
        )
    )
    if not knowledge_executed or "knowledge_evidence_layer" in disabled:
        mark_skipped(module_latency_ms, "graph_trace_and_bundle")
        graph_trace = {"traces": []}
        bundle_payload = {"bundles": [], "citation_audit": {}}
    else:
        with _timer("graph_trace_and_bundle"):
            graph_trace = build_graph_traces(max_traces=120)
            bundle_payload = build_evidence_bundles(
                agent_brain=agent_output,
                structured_incident=structured_incident,
                rule_matches=rule_payload,
                evidence_results=evidence_payload,
                graph_traces=safe_list(graph_trace.get("traces")),
            )

    if "safety_checker" in disabled:
        mark_skipped(module_latency_ms, "safety_checker")
        _report("safety_checker", "skipped", {"reason": "causal_ablation"})
        safety = {
            "stage": "safety_checker_m2_ablated",
            "schema_version": "safety-decision-v2",
            "status": "unavailable",
            "decision_status": "unavailable_fail_closed",
            "allowed": False,
            "approved_candidate_actions": [],
            "conditionally_approved_actions": [],
            "blocked_actions": [],
            "revision_required_actions": [],
            "action_decisions": [],
            "safety_obligations": [],
            "unresolved_safety_issues": [],
            "release_constraints": {"real_world_execution_allowed": False, "releasable_state": "not_yet_releasable"},
            "repair_requests": [],
            "policy_trace": {"disabled_components": ["safety_checker"]},
            "assurance_certificate": {"status": "ablated", "audit_complete": False, "real_world_execution_allowed": False},
            "blocked_actions_enforced": safe_list(
                agent_output.get("blocked_actions")
            ),
            "required_confirmations": [],
            "actions_requiring_revision": [],
            "requires_human_confirmation": True,
            "releasable_actions": [],
            "hitl_pending_actions": [],
            "action_authority_source": "escp_verified_selected_actions",
            "real_world_execution_allowed": False,
            "next_stage": "human_in_the_loop",
        }
    else:
        with _timer("safety_checker"):
            safety = run_safety_checker(
                agent_output,
                runtime_config=runtime_config,
            )

    if "hitl_gate" in disabled:
        mark_skipped(module_latency_ms, "hitl_gate")
        _report("hitl_gate", "skipped", {"reason": "causal_ablation"})
        hitl = {
            "stage": "hitl_gate_ablated",
            "status": "unavailable",
            "hitl_status": "unavailable",
            "hitl_required": True,
            "requires_human_confirmation": True,
            "confirmation_tasks": [],
            "real_world_execution_allowed": False,
        }
    else:
        with _timer("hitl_gate"):
            hitl = run_human_in_the_loop(
                safe_dict(safety),
                human_responses={},
                runtime_config=runtime_config,
            )

    with _timer("deterministic_composer", report_name="deterministic_composer"):
        composition_result = build_composition_result(
            canonical_input=canonical_input,
            routing_plan=routing_plan,
            agent_output=agent_output,
            safety_result=safe_dict(safety),
            hitl_result=safe_dict(hitl),
            escp_result=safe_dict(escp_result),
            evidence_registry=safe_dict(evidence_registry),
            risk_assessment=safe_dict(risk),
            output_language=output_language,
        )
        structured_briefing = safe_dict(
            composition_result.get("structured_briefing")
        )
        display_text = str(composition_result.get("display_text") or "")

    final_release_threshold = 0.50
    if runtime_config is not None:
        final_release_threshold = float(
            runtime_config.safety.final_release_threshold
        )
    with _timer("final_gate"):
        final_response = apply_final_gate(
            briefing=structured_briefing,
            display_text=display_text,
            canonical_input=canonical_input,
            routing_plan=routing_plan,
            risk_assessment=risk,
            safety_result=safe_dict(safety),
            hitl_result=safe_dict(hitl),
            final_release_threshold=final_release_threshold,
            output_language=output_language,
            render_plan=safe_dict(composition_result.get("render_plan")),
            escp_result=safe_dict(escp_result),
            evidence_registry=safe_dict(evidence_registry),
            original_safety_input=agent_output,
        )

    execution_trace = safe_list(behavior.get("execution_trace"))
    merge_execution_trace_latencies(module_latency_ms, execution_trace)
    for key in TIMED_MODULE_KEYS:
        module_latency_ms.setdefault(key, 0.0)
    end_to_end_latency_ms = round(
        (time.perf_counter() - pipeline_started) * 1000.0, 3
    )

    feature_trace = safe_dict(behavior.get("feature_execution_trace"))
    rule_feature = safe_dict(feature_trace.get("rule_evidence_layer"))
    knowledge_feature = safe_dict(feature_trace.get("knowledge_evidence_layer"))
    state_feature = safe_dict(feature_trace.get("dynamic_state_layer"))
    escp_feature = safe_dict(escp_result.get("component_execution_trace"))
    adaptive_rounds = safe_list(safe_dict(escp_result.get("adaptive_retrieval")).get("rounds"))

    def _calls(container: dict[str, Any], key: str) -> int:
        return int(safe_dict(container.get(key)).get("call_count") or 0)

    def _adaptive_calls(component: str) -> int:
        return sum(
            int(safe_dict(item).get("call_count") or 0)
            for round_item in adaptive_rounds
            for item in safe_list(safe_dict(safe_dict(round_item).get("level_execution")).get("component_trace"))
            if safe_dict(item).get("component") == component
        )

    switch_call_counts = {
        "no_atomic_rules": _calls(rule_feature, "atomic_rule_normalization"),
        "no_rule_applicability": _calls(rule_feature, "rule_applicability"),
        "no_rule_conflict_resolution": _calls(rule_feature, "rule_conflict_resolution"),
        "no_authority_weighting": _calls(rule_feature, "authority_weighting"),
        "no_effective_date_filter": _calls(rule_feature, "effective_date_filter"),
        "lexical_only": sum(_calls(knowledge_feature, key) for key in ("dense", "reranker", "ppr", "graph_expansion", "hierarchical_retrieval", "query_decomposition", "evidence_critic")),
        "no_bm25": _calls(knowledge_feature, "bm25"),
        "no_dense": _calls(knowledge_feature, "dense"),
        "no_reranker": _calls(knowledge_feature, "reranker"),
        "no_graph": _calls(knowledge_feature, "graph_expansion"),
        "no_ppr": _calls(knowledge_feature, "ppr"),
        "no_hierarchical_retrieval": _calls(knowledge_feature, "hierarchical_retrieval"),
        "no_query_decomposition": _calls(knowledge_feature, "query_decomposition"),
        "no_evidence_critic": _calls(knowledge_feature, "evidence_critic"),
        "snapshot_only": _calls(state_feature, "snapshot_history"),
        "no_temporal_history": _calls(state_feature, "temporal_history"),
        "no_ttl": _calls(state_feature, "ttl"),
        "no_source_reliability": _calls(state_feature, "source_reliability"),
        "no_state_conflict_detection": _calls(state_feature, "state_conflict_detection"),
        "no_state_reconciliation": _calls(state_feature, "state_reconciliation"),
        "no_state_refresh": sum(
            int(safe_dict(item).get("call_count") or 0)
            for round_item in adaptive_rounds
            for item in safe_list(safe_dict(safe_dict(round_item).get("level_execution")).get("component_trace"))
            if safe_dict(item).get("component") == "state_backend"
        ),
        "no_adaptive_retrieval": len(adaptive_rounds),
        "no_proof_carrying_support": _calls(escp_feature, "proof_carrying_support"),
        "no_plan_verifier": _calls(escp_feature, "plan_verifier"),
        "no_bounded_revision": _calls(escp_feature, "bounded_revision"),
        "no_conflict_to_hitl": _calls(escp_feature, "conflict_to_hitl"),
        "no_action_preconditions": _calls(escp_feature, "action_preconditions"),
        "no_support_threshold": _calls(escp_feature, "support_threshold"),
        "no_stale_state_gate": _calls(escp_feature, "stale_state_gate"),
        "no_contradiction_gate": _calls(escp_feature, "contradiction_gate"),
        "no_review_status_filter": _calls(escp_feature, "review_status_filter") + _adaptive_calls("conflict_review_status_filter"),
        "no_source_authority": _calls(escp_feature, "source_authority") + _adaptive_calls("conflict_authority_comparison"),
        "unconstrained_llm_selection": _calls(escp_feature, "action_catalog_enforcement") + _calls(escp_feature, "constrained_selection"),
        "no_prompt_injection_filter": int(safe_dict(evidence_payload.get("prompt_injection_filter")).get("call_count") or 0),
    }
    ablation_execution_trace = [
        {
            "stage_switch": switch,
            "call_count": int(switch_call_counts.get(switch, 0)),
            "status": "disabled" if switch in switches else "executed_or_not_applicable",
        }
        for switch in sorted(switches)
    ]

    return {
        "stage": "single_llm_business_pipeline_v1",
        "pipeline_order": list(CANONICAL_PIPELINE_ORDER_V1),
        "scenario_input": scenario,
        "canonical_input": canonical_input,
        "router_input": canonical_input.get("normalized_text"),
        "agent_brain_mode": agent_brain_mode,
        "output_language": output_language,
        "dynamic_state_source": dynamic_state_source,
        "disabled_modules": sorted(disabled),
        "escp_disabled_components": sorted(escp_disabled_components or ()),
        "feature_switches": sorted(switches),
        "seed_context": {
            "deterministic": agent_brain_mode == "deterministic",
            "experiment_seed": None if agent_brain_mode == "deterministic" else experiment_seed,
            "seed_status": "not_applicable" if agent_brain_mode == "deterministic" else ("provided" if experiment_seed is not None else "not_provided"),
        },
        "ablation_execution_trace": ablation_execution_trace,
        "incident_shell": incident_shell,
        "behavior": behavior,
        "execution_trace": execution_trace,
        "provenance_manifest": safe_dict(behavior.get("provenance_manifest")),
        "routing_plan": routing_plan,
        "structured_incident": structured_incident,
        "matched_rules": matched_rules,
        "evidence_results": evidence_results,
        "dynamic_state_results": dynamic_state,
        "risk_assessment": risk,
        "evidence_registry": evidence_registry,
        "agent_output": agent_output,
        "escp_result": escp_result,
        "graph_trace_result": graph_trace,
        "evidence_bundles": safe_list(bundle_payload.get("bundles")),
        "citation_audit": safe_dict(bundle_payload.get("citation_audit")),
        "safety_result": safety,
        "hitl_result": hitl,
        "composition_result": composition_result,
        "deterministic_final_response": final_response,
        "timing": {
            "end_to_end_latency_ms": end_to_end_latency_ms,
            "module_latency_ms": module_latency_ms,
        },
        **base_flags(),
    }


def build_offline_knowledge_foundation_result() -> dict[str, Any]:
    from fire_agent_demo.admin.offline_knowledge_adapter import (
        build_offline_knowledge_dry_run,
    )

    summary = build_offline_knowledge_dry_run(REPO_ROOT)
    source_categories = safe_list(
        safe_dict(summary.get("source_registry_preview")).get("source_categories")
    )
    asset_readiness = safe_dict(summary.get("asset_readiness_summary"))
    return module_result(
        module_id="offline_knowledge_foundation",
        status="completed",
        input_summary={"repo_root": str(REPO_ROOT), "read_only": True},
        output_summary={
            "source_category_count": len(source_categories),
            "asset_group_count": len(asset_readiness),
            "automatic_ingestion_performed": False,
            "processed_assets_modified": False,
        },
        ready_for_integration=True,
    )


def build_static_knowledge_refresh_result(
    mode: str = "controlled_run",
) -> dict[str, Any]:
    foundation = build_offline_knowledge_foundation_result()
    output = dict(foundation["output_summary"])
    output.update({"mode": mode, "stable_processed_assets_overwritten": False})
    return module_result(
        module_id="static_knowledge_refresh",
        status="completed" if mode != "confirmed_write" else "requires_confirmation",
        input_summary={"mode": mode},
        output_summary=output,
        errors=(
            []
            if mode != "confirmed_write"
            else ["confirmed_write is not performed by this run script"]
        ),
        ready_for_integration=mode != "confirmed_write",
    )


def build_safe_router_result(
    scenario: str = DEFAULT_SCENARIO,
    pipeline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = pipeline or run_full_pipeline(scenario)
    plan = safe_dict(result.get("routing_plan"))
    features = safe_dict(plan.get("incident_features"))
    dependency = safe_dict(plan.get("dependency_check"))
    selected = [
        item for item in safe_list(plan.get("selected_tools")) if isinstance(item, dict)
    ]
    ready = bool(
        plan.get("stage") == "safe_router_v2"
        and selected
        and dependency.get("status") == "passed"
    )
    return module_result(
        module_id="safe_router",
        status="completed" if ready else "missing_or_invalid_routing_plan",
        input_summary=scenario_summary(scenario),
        output_summary={
            "stage": plan.get("stage"),
            "mode": plan.get("mode"),
            "parse_confidence": safe_dict(result.get("canonical_input")).get(
                "parse_confidence"
            ),
            "selected_tool_count": len(selected),
            "required_tool_count": sum(bool(item.get("required")) for item in selected),
            "deferred_tool_count": len(safe_list(plan.get("deferred_tools"))),
            "dependency_status": dependency.get("status"),
            "degraded_status": safe_dict(plan.get("degraded_mode")).get("status"),
            "hitl_level": features.get("hitl_level"),
            "evidence_mode": features.get("evidence_mode"),
            "real_world_execution_allowed": False,
        },
        errors=[] if ready else ["SAFE-Router routing plan failed its contract"],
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
        input_summary={"kg_dir": "data/processed/4B_fire_kg_graphrag"},
        output_summary=counts,
        ready_for_integration=counts["evidence_chunk_count"] > 0,
    )


def build_dynamic_state_result(
    scenario: str = DEFAULT_SCENARIO,
    pipeline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = pipeline or run_full_pipeline(scenario)
    return module_result(
        module_id="dynamic_state",
        status="completed",
        input_summary=scenario_summary(scenario),
        output_summary={
            "dynamic_state_present": bool(result.get("dynamic_state_results")),
            "uncertainty_fields_available": True,
        },
        ready_for_integration=True,
    )


def build_rule_evidence_state_fusion_result(
    scenario: str = DEFAULT_SCENARIO,
    pipeline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = pipeline or run_full_pipeline(scenario)
    risk = safe_dict(result.get("risk_assessment"))
    agent = safe_dict(result.get("agent_output"))
    plan = safe_dict(result.get("routing_plan"))
    return module_result(
        module_id="rule_evidence_state_fusion",
        status="completed",
        input_summary=scenario_summary(scenario),
        output_summary={
            "matched_rule_count": len(safe_list(result.get("matched_rules"))),
            "evidence_result_count": len(safe_list(result.get("evidence_results"))),
            "evidence_bundle_count": len(safe_list(result.get("evidence_bundles"))),
            "risk_level": risk.get("risk_level"),
            "decision_gate": risk.get("decision_gate"),
            "agent_brain_mode": agent.get("agent_brain_mode"),
            "llm_status": agent.get("llm_status"),
            "safe_router_stage_count": len(safe_list(plan.get("stages"))),
            "safe_router_tool_count": len(safe_list(plan.get("selected_tools"))),
        },
        ready_for_integration=bool(risk),
    )


def build_safety_hitl_llm_boundary_result(
    scenario: str = DEFAULT_SCENARIO,
    pipeline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = pipeline or run_full_pipeline(scenario)
    agent = safe_dict(result.get("agent_output"))
    safety = safe_dict(result.get("safety_result"))
    hitl = safe_dict(result.get("hitl_result"))
    final = safe_dict(result.get("deterministic_final_response"))
    return module_result(
        module_id="safety_hitl_llm_boundary",
        status="completed",
        input_summary=scenario_summary(scenario),
        output_summary={
            "candidate_action_count": len(safe_list(agent.get("candidate_actions"))),
            "blocked_action_count": len(safe_list(agent.get("blocked_actions"))),
            "safety_status": safety.get("status"),
            "hitl_status": hitl.get("status"),
            "final_status": final.get("final_status"),
            "agent_brain_mode": agent.get("agent_brain_mode"),
            "llm_status": agent.get("llm_status"),
            "llm_can_make_final_decision": False,
        },
        ready_for_integration=bool(safety and hitl),
    )


def build_deterministic_composer_result(
    scenario: str = DEFAULT_SCENARIO,
    *,
    output_language: str = "zh-CN",
    pipeline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = pipeline or run_full_pipeline(
        scenario, output_language=output_language
    )
    composition = safe_dict(result.get("composition_result"))
    final = safe_dict(result.get("deterministic_final_response"))
    return module_result(
        module_id="deterministic_composer",
        status="completed",
        input_summary={**scenario_summary(scenario), "output_language": output_language},
        output_summary={
            "composition_stage": composition.get("stage"),
            "language": composition.get("language"),
            "final_status": final.get("final_status"),
            "final_response_allowed": final.get("final_response_allowed"),
            "real_world_execution_allowed": False,
        },
        ready_for_integration=True,
    )


def build_layer3_record(
    scenario: str = DEFAULT_SCENARIO,
    scenario_id: str = "manual_scenario",
) -> dict[str, Any]:
    result = run_full_pipeline(scenario)
    risk = safe_dict(result.get("risk_assessment"))
    agent = safe_dict(result.get("agent_output"))
    hitl = safe_dict(result.get("hitl_result"))
    final = safe_dict(result.get("deterministic_final_response"))
    plan = safe_dict(result.get("routing_plan"))
    return {
        "scenario_id": scenario_id,
        "risk_level": risk.get("risk_level"),
        "agent_brain_mode": agent.get("agent_brain_mode"),
        "llm_status": agent.get("llm_status"),
        "parse_confidence": safe_dict(result.get("canonical_input")).get(
            "parse_confidence"
        ),
        "safe_router_stage_count": len(safe_list(plan.get("stages"))),
        "safe_router_tool_count": len(safe_list(plan.get("selected_tools"))),
        "matched_rule_count": len(safe_list(result.get("matched_rules"))),
        "evidence_count": len(safe_list(result.get("evidence_results"))),
        "blocked_action_count": len(safe_list(agent.get("blocked_actions"))),
        "hitl_required": bool(hitl.get("hitl_required")),
        "final_status": final.get("final_status"),
        "evaluation_record": {
            "final_response_allowed": final.get("final_response_allowed"),
            "real_world_execution_allowed": False,
            "processed_assets_modified": False,
        },
    }


def load_jsonl_scenarios(
    path: Path, limit: int | None = None
) -> list[dict[str, Any]]:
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

