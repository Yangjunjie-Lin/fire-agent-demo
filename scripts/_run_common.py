from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
DEFAULT_SCENARIO = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"


def configure_import_paths() -> None:
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))


def dump_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def count_jsonl(path: Path) -> int:
    if not path.exists() or not path.is_file():
        return 0
    with path.open("r", encoding="utf-8") as file:
        return sum(1 for line in file if line.strip())


def scenario_summary(scenario: str) -> dict[str, Any]:
    preview = scenario[:80]
    return {
        "scenario_length": len(scenario),
        "scenario_preview": f"{preview}..." if len(scenario) > len(preview) else preview,
        "truncated": len(scenario) > len(preview),
    }


def safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def base_flags() -> dict[str, Any]:
    return {
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
    }


def build_module_result(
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


def build_offline_knowledge_foundation_result() -> dict[str, Any]:
    configure_import_paths()
    from fire_agent_demo.admin.offline_knowledge_adapter import build_offline_knowledge_dry_run

    summary = build_offline_knowledge_dry_run(REPO_ROOT)
    source_categories = safe_list(safe_dict(summary.get("source_registry_preview")).get("source_categories"))
    asset_readiness = safe_dict(summary.get("asset_readiness_summary"))
    return build_module_result(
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
    if mode == "confirmed_write":
        return build_module_result(
            module_id="static_knowledge_refresh",
            status="forbidden_without_explicit_future_review",
            input_summary={"mode": mode},
            output_summary={
                "confirmed_write_requested": True,
                "stable_processed_assets_overwritten": False,
            },
            errors=["confirmed_write is not enabled in this run-oriented refactor"],
            ready_for_integration=False,
        )

    foundation = build_offline_knowledge_foundation_result()
    output = dict(foundation["output_summary"])
    output.update(
        {
            "mode": mode,
            "stable_processed_assets_overwritten": False,
            "candidate_refresh_preview_available": True,
        }
    )
    return build_module_result(
        module_id="static_knowledge_refresh",
        status="completed",
        input_summary={"mode": mode, "default_safe_mode": "controlled_run"},
        output_summary=output,
        ready_for_integration=True,
    )


def build_kg_graphrag_evidence_result() -> dict[str, Any]:
    kg_dir = REPO_ROOT / "data" / "processed" / "4B_fire_kg_graphrag"
    counts = {
        "evidence_chunk_count": count_jsonl(kg_dir / "evidence_chunks.jsonl"),
        "entity_count": count_jsonl(kg_dir / "entities.jsonl"),
        "relation_count": count_jsonl(kg_dir / "relations.jsonl"),
        "triple_count": count_jsonl(kg_dir / "triples.jsonl"),
    }
    citation_coverage_preview = 1.0 if counts["evidence_chunk_count"] and counts["triple_count"] else 0.0
    return build_module_result(
        module_id="kg_graphrag_evidence",
        status="completed" if kg_dir.exists() else "missing_assets",
        input_summary={"kg_dir": "data/processed/4B_fire_kg_graphrag", "read_only": True},
        output_summary={
            **counts,
            "citation_coverage_preview": citation_coverage_preview,
            "graphrag_ready_evidence_available": counts["evidence_chunk_count"] > 0,
        },
        ready_for_integration=counts["evidence_chunk_count"] > 0,
    )


def run_online_incident_flow(scenario: str = DEFAULT_SCENARIO) -> dict[str, Any]:
    """Run the current research pipeline directly.

    This replaces the old dependency on scripts/demo/40_demo_integrated_prototype_walkthrough.py.
    """
    configure_import_paths()

    from fire_agent_demo.agent.behavior import run_behavior_demo
    from fire_agent_demo.agent.brain_router import run_agent_brain_with_mode
    from fire_agent_demo.agent.final_response_composer import compose_final_response
    from fire_agent_demo.agent.human_in_the_loop import run_human_in_the_loop
    from fire_agent_demo.agent.response_composer import compose_response
    from fire_agent_demo.agent.safety_checker import run_safety_checker
    from fire_agent_demo.assessment.risk_assessment import run_risk_confidence_assessment
    from fire_agent_demo.knowledge.evidence_bundle import build_evidence_bundles
    from fire_agent_demo.knowledge.evidence_trace import build_graph_traces

    behavior_payload = run_behavior_demo(scenario)

    structured_incident = safe_dict(behavior_payload.get("structured_incident"))
    rule_matches_payload = safe_dict(behavior_payload.get("rule_matches"))
    evidence_payload = safe_dict(behavior_payload.get("evidence_results"))

    matched_rules = [
        item
        for item in safe_list(rule_matches_payload.get("matches"))
        if isinstance(item, dict)
    ]
    evidence_results = [
        item
        for item in safe_list(evidence_payload.get("matches"))
        if isinstance(item, dict)
    ]

    dynamic_state_results = safe_dict(behavior_payload.get("tool_results"))

    risk_assessment = run_risk_confidence_assessment(behavior_payload)

    agent_output = run_agent_brain_with_mode(
        behavior_payload,
        mode="rule_based",
        enable_llm=False,
    )

    graph_trace_result = build_graph_traces(max_traces=120)

    bundle_payload = build_evidence_bundles(
        agent_brain=safe_dict(agent_output),
        structured_incident=structured_incident,
        rule_matches=rule_matches_payload,
        evidence_results=evidence_payload,
        graph_traces=safe_list(graph_trace_result.get("traces")),
    )

    evidence_bundles = safe_list(bundle_payload.get("bundles"))
    citation_audit = safe_dict(bundle_payload.get("citation_audit"))

    try:
        response_composer_output = compose_response(
            safe_dict(agent_output),
            input_text=scenario,
        )
    except Exception as exc:
        response_composer_output = {
            "stage": "response_composer_adapter",
            "status": "degraded",
            "reason": str(exc),
        }

    safety_result = run_safety_checker(safe_dict(agent_output))

    hitl_result = run_human_in_the_loop(
        safe_dict(safety_result),
        human_responses={},
    )

    final_payload = {
        "input": scenario,
        "behavior": behavior_payload,
        "agent_brain": agent_output,
        "response_composer": response_composer_output,
        "safety_checker": safety_result,
        "human_in_the_loop": hitl_result,
    }

    deterministic_final_response = compose_final_response(
        final_payload,
        input_text=scenario,
    )

    return {
        "stage": "run_oriented_full_pipeline_v1",
        "scenario_input": scenario,
        "structured_incident": structured_incident,
        "matched_rules": matched_rules,
        "evidence_results": evidence_results,
        "dynamic_state_results": dynamic_state_results,
        "risk_assessment": risk_assessment,
        "agent_output": agent_output,
        "response_composer_output": response_composer_output,
        "graph_trace_result": graph_trace_result,
        "evidence_bundles": evidence_bundles,
        "citation_audit": citation_audit,
        "safety_result": safety_result,
        "hitl_result": hitl_result,
        "deterministic_final_response": deterministic_final_response,
        "run_summary": {
            "status": "completed",
            "matched_rule_count": len(matched_rules),
            "evidence_result_count": len(evidence_results),
            "evidence_bundle_count": len(evidence_bundles),
            "citation_coverage": citation_audit.get("citation_coverage"),
            "final_status": safe_dict(deterministic_final_response).get("final_status"),
            "final_response_allowed": safe_dict(deterministic_final_response).get("final_response_allowed"),
        },
        **base_flags(),
    }


def build_dynamic_state_result(
    scenario: str = DEFAULT_SCENARIO,
    online_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = online_result or run_online_incident_flow(scenario)
    dynamic_state = result.get("dynamic_state_results")
    dynamic_items = safe_list(dynamic_state)
    return build_module_result(
        module_id="dynamic_state",
        status="completed",
        input_summary=scenario_summary(scenario),
        output_summary={
            "dynamic_state_present": bool(dynamic_items or dynamic_state),
            "dynamic_state_result_count": len(dynamic_items),
            "freshness_available": bool(dynamic_items or dynamic_state),
            "confidence_fields_available": bool(dynamic_items or dynamic_state),
            "uncertainty_fields_available": True,
        },
        ready_for_integration=True,
    )


def build_rule_evidence_state_fusion_result(
    scenario: str = DEFAULT_SCENARIO,
    online_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = online_result or run_online_incident_flow(scenario)
    risk = safe_dict(result.get("risk_assessment"))
    agent_output = safe_dict(result.get("agent_output"))
    return build_module_result(
        module_id="rule_evidence_state_fusion",
        status="completed",
        input_summary=scenario_summary(scenario),
        output_summary={
            "matched_rule_count": len(safe_list(result.get("matched_rules"))),
            "evidence_result_count": len(safe_list(result.get("evidence_results"))),
            "evidence_bundle_count": len(safe_list(result.get("evidence_bundles"))),
            "risk_level": risk.get("risk_level"),
            "decision_gate": risk.get("decision_gate"),
            "confidence_level": risk.get("confidence_level"),
            "missing_confirmation_count": len(safe_list(agent_output.get("missing_confirmations"))),
        },
        ready_for_integration=bool(risk),
    )


def build_safety_hitl_llm_boundary_result(
    scenario: str = DEFAULT_SCENARIO,
    online_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = online_result or run_online_incident_flow(scenario)
    agent_output = safe_dict(result.get("agent_output"))
    safety = safe_dict(result.get("safety_result"))
    hitl = safe_dict(result.get("hitl_result"))
    final_response = safe_dict(result.get("deterministic_final_response"))
    return build_module_result(
        module_id="safety_hitl_llm_boundary",
        status="completed",
        input_summary=scenario_summary(scenario),
        output_summary={
            "candidate_action_count": len(safe_list(agent_output.get("candidate_actions"))),
            "blocked_action_count": len(safe_list(agent_output.get("blocked_actions"))),
            "safety_status": safety.get("status"),
            "hitl_status": hitl.get("status"),
            "hitl_required": hitl.get("status") == "awaiting_human_confirmation",
            "final_status": final_response.get("final_status"),
            "final_response_allowed": final_response.get("final_response_allowed"),
            "llm_can_make_final_decision": False,
        },
        ready_for_integration=bool(safety and hitl),
    )


def build_llm_briefing_result(
    scenario: str = DEFAULT_SCENARIO,
    *,
    allow_llm: bool = False,
    online_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = online_result or run_online_incident_flow(scenario)
    final_response = safe_dict(result.get("deterministic_final_response"))
    status = "deterministic_briefing_used"
    errors: list[str] = []
    if allow_llm:
        status = "llm_not_enabled_by_run_script"
        errors.append("LLM briefing is not enabled by this safe run script.")
    return build_module_result(
        module_id="llm_briefing",
        status=status,
        input_summary={**scenario_summary(scenario), "allow_llm_requested": allow_llm},
        output_summary={
            "llm_enabled": False,
            "deterministic_briefing_available": bool(final_response),
            "final_status": final_response.get("final_status"),
            "final_response_allowed": final_response.get("final_response_allowed"),
            "llm_can_make_final_decision": False,
        },
        errors=errors,
        ready_for_integration=True,
    )


def build_layer3_record(
    scenario: str = DEFAULT_SCENARIO,
    *,
    scenario_id: str = "manual_scenario",
) -> dict[str, Any]:
    result = run_online_incident_flow(scenario)
    risk = safe_dict(result.get("risk_assessment"))
    agent_output = safe_dict(result.get("agent_output"))
    hitl = safe_dict(result.get("hitl_result"))
    final_response = safe_dict(result.get("deterministic_final_response"))
    citation_audit = safe_dict(result.get("citation_audit"))
    return {
        "scenario_id": scenario_id,
        "risk_level": risk.get("risk_level"),
        "matched_rule_count": len(safe_list(result.get("matched_rules"))),
        "evidence_count": len(safe_list(result.get("evidence_results"))),
        "evidence_bundle_count": len(safe_list(result.get("evidence_bundles"))),
        "blocked_action_count": len(safe_list(agent_output.get("blocked_actions"))),
        "hitl_required": hitl.get("status") == "awaiting_human_confirmation",
        "final_status": final_response.get("final_status"),
        "evaluation_record": {
            "citation_coverage": citation_audit.get("citation_coverage"),
            "final_response_allowed": final_response.get("final_response_allowed"),
            "real_world_execution_allowed": False,
            "processed_assets_modified": False,
        },
    }


def load_jsonl_scenarios(path: Path, *, limit: int | None = None) -> list[dict[str, Any]]:
    scenarios: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            item = json.loads(line)
            if isinstance(item, dict):
                scenarios.append(item)
            if limit is not None and len(scenarios) >= limit:
                break
    return scenarios


def scenario_text_from_record(record: dict[str, Any]) -> str:
    for key in ("scenario", "scenario_text", "raw_input", "description"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return DEFAULT_SCENARIO

