"""Module-run result views for offline scenario/module CLIs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fire_agent_demo.shared.paths import REPO_ROOT
from fire_agent_demo.shared.runtime_flags import DEFAULT_SCENARIO, base_flags, extract_matches
from fire_agent_demo.shared.serialization.collections import safe_dict, safe_list
from fire_agent_demo.shared.serialization.jsonl import count_jsonl


def scenario_summary(scenario: str) -> dict[str, Any]:
    preview = scenario[:80]
    return {
        "scenario_length": len(scenario),
        "scenario_preview": f"{preview}..." if len(scenario) > len(preview) else preview,
        "truncated": len(scenario) > len(preview),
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


def build_safe_router_result(
    scenario: str = DEFAULT_SCENARIO,
    pipeline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline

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
    from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline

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
    from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline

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
    from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline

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
    from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline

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
    from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline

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


__all__ = [
    "DEFAULT_SCENARIO",
    "base_flags",
    "build_deterministic_composer_result",
    "build_dynamic_state_result",
    "build_kg_graphrag_evidence_result",
    "build_layer3_record",
    "build_rule_evidence_state_fusion_result",
    "build_safe_router_result",
    "build_safety_hitl_llm_boundary_result",
    "extract_matches",
    "load_jsonl_scenarios",
    "module_result",
    "scenario_summary",
    "scenario_text_from_record",
]
