from __future__ import annotations

import argparse
import json
import sys
import traceback
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.agent.behavior import run_behavior_demo
from fire_agent_demo.agent.brain_router import run_agent_brain_with_mode
from fire_agent_demo.agent.final_response_composer import compose_final_response
from fire_agent_demo.agent.human_in_the_loop import run_human_in_the_loop
from fire_agent_demo.agent.response_composer import compose_response
from fire_agent_demo.agent.safety_checker import run_safety_checker
from fire_agent_demo.agent.secure_orchestrator import maybe_generate_llm_briefing
from fire_agent_demo.assessment.risk_assessment import run_risk_confidence_assessment
from fire_agent_demo.knowledge.evidence_bundle import build_evidence_bundles
from fire_agent_demo.knowledge.evidence_trace import build_graph_traces


DEFAULT_SCENARIO = (
    "Shopping mall third-floor electrical room fire, heavy smoke, possible "
    "trapped people, east evacuation route blocked. / "
    "购物中心三楼电气间起火，浓烟较大，疑似有人被困，东侧疏散通道被堵塞。"
)

REQUIRED_STAGE_NAMES = [
    "scenario_input",
    "structured_incident",
    "rule_matching",
    "evidence_retrieval",
    "dynamic_state",
    "risk_confidence",
    "agent_brain",
    "evidence_bundle",
    "safety_checker",
    "hitl",
    "deterministic_final_response",
    "llm_briefing",
    "output_safety",
    "final_display",
    "integrated_run_summary",
]

CORE_STAGE_NAMES = {
    "scenario_input",
    "structured_incident",
    "rule_matching",
    "evidence_retrieval",
    "dynamic_state",
    "risk_confidence",
    "agent_brain",
    "evidence_bundle",
    "safety_checker",
    "hitl",
    "deterministic_final_response",
    "final_display",
}


@dataclass
class StageStatus:
    stage: str
    status: str
    summary: str
    warnings: list[str] = field(default_factory=list)
    input_keys: list[str] = field(default_factory=list)
    output_keys: list[str] = field(default_factory=list)
    safe_by_default: bool = True
    reason: str | None = None


@dataclass
class PrototypeRunContext:
    scenario_input: str
    structured_incident: dict[str, Any] | None = None
    matched_rules: list[dict[str, Any]] = field(default_factory=list)
    evidence_results: list[dict[str, Any]] = field(default_factory=list)
    dynamic_state_results: dict[str, Any] = field(default_factory=dict)
    risk_assessment: dict[str, Any] | None = None
    agent_output: dict[str, Any] | None = None
    response_composer_output: dict[str, Any] | None = None
    graph_trace_result: dict[str, Any] | None = None
    evidence_bundles: list[dict[str, Any]] = field(default_factory=list)
    citation_audit: dict[str, Any] = field(default_factory=dict)
    safety_result: dict[str, Any] | None = None
    hitl_result: dict[str, Any] | None = None
    deterministic_final_response: dict[str, Any] | None = None
    llm_briefing: dict[str, Any] | None = None
    output_safety_result: dict[str, Any] | None = None
    final_display: dict[str, Any] | None = None
    stage_statuses: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    run_summary: dict[str, Any] = field(default_factory=dict)
    behavior_payload: dict[str, Any] = field(default_factory=dict)


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _dict_keys(value: Any) -> list[str]:
    return sorted(str(key) for key in value.keys()) if isinstance(value, dict) else []


def _record_stage(
    context: PrototypeRunContext,
    *,
    stage: str,
    status: str,
    summary: str,
    warnings: list[str] | None = None,
    input_keys: list[str] | None = None,
    output_keys: list[str] | None = None,
    reason: str | None = None,
    safe_by_default: bool = True,
) -> None:
    stage_warnings = warnings or []
    context.stage_statuses.append(
        asdict(
            StageStatus(
                stage=stage,
                status=status,
                summary=summary,
                warnings=stage_warnings,
                input_keys=input_keys or [],
                output_keys=output_keys or [],
                safe_by_default=safe_by_default,
                reason=reason,
            )
        )
    )
    context.warnings.extend(stage_warnings)


def _record_error(context: PrototypeRunContext, *, stage: str, exc: BaseException) -> None:
    context.errors.append(
        {
            "stage": stage,
            "error_type": type(exc).__name__,
            "message": str(exc),
            "traceback_tail": traceback.format_exc(limit=4),
        }
    )
    _record_stage(
        context,
        stage=stage,
        status="error",
        summary=f"Core stage failed: {type(exc).__name__}: {exc}",
        warnings=["Integrated walkthrough stopped before later stages."],
        reason=str(exc),
    )


def _status_for_count(count: int) -> str:
    return "completed" if count > 0 else "degraded"


def _extract_matches(payload: Any) -> list[dict[str, Any]]:
    return [item for item in _as_list(_as_dict(payload).get("matches")) if isinstance(item, dict)]


def _build_human_responses(
    safety_result: dict[str, Any] | None,
    *,
    simulate_human_approval: bool,
) -> dict[str, Any]:
    if not simulate_human_approval:
        return {}

    responses: dict[str, Any] = {}
    for item in _as_list(_as_dict(safety_result).get("required_confirmations")):
        if not isinstance(item, dict):
            continue
        confirmation_id = item.get("confirmation_id") or item.get("id")
        if confirmation_id:
            responses[str(confirmation_id)] = {
                "status": "approved",
                "operator": "integrated_demo_operator",
                "note": "Approved in integrated research demo mode only; not real-world authorization.",
            }
    return responses


def _build_final_display(context: PrototypeRunContext) -> dict[str, Any]:
    deterministic = _as_dict(context.deterministic_final_response)
    deterministic_text = str(deterministic.get("display_text") or "")
    llm = _as_dict(context.llm_briefing)

    if llm.get("status") == "ok" and llm.get("content"):
        return {
            "stage": "final_display_v1",
            "status": "completed",
            "source": "constrained_llm_briefing",
            "fallback_used": False,
            "summary": "Final display uses output-safety-checked LLM briefing.",
            "display_text": llm.get("content"),
            "real_world_execution_allowed": False,
        }

    fallback_reason = "LLM disabled or unavailable."
    if llm.get("status") == "blocked_by_output_safety":
        fallback_reason = "LLM briefing blocked by output safety checker."
    elif llm.get("status") in {"failed", "skipped", "blocked"}:
        fallback_reason = str(llm.get("reason") or fallback_reason)

    return {
        "stage": "final_display_v1",
        "status": "completed" if deterministic_text else "degraded",
        "source": "deterministic_final_response",
        "fallback_used": True,
        "fallback_reason": fallback_reason,
        "summary": "Final display falls back to deterministic safety-gated response.",
        "display_text": deterministic_text,
        "real_world_execution_allowed": False,
    }


def _finalize_run_summary(
    context: PrototypeRunContext,
    *,
    allow_llm: bool,
    simulate_human_approval: bool,
) -> None:
    current_stage_names = {item.get("stage") for item in context.stage_statuses}
    future_stage_names = current_stage_names | {"integrated_run_summary"}
    missing_stage_statuses = [
        stage for stage in REQUIRED_STAGE_NAMES if stage not in future_stage_names
    ]

    completed = [item["stage"] for item in context.stage_statuses if item.get("status") == "completed"]
    skipped = [item["stage"] for item in context.stage_statuses if item.get("status") == "skipped"]
    degraded = [item["stage"] for item in context.stage_statuses if item.get("status") == "degraded"]
    errors = [item["stage"] for item in context.stage_statuses if item.get("status") == "error"]

    final_response = _as_dict(context.deterministic_final_response)
    hitl_result = _as_dict(context.hitl_result)
    llm = _as_dict(context.llm_briefing)
    core_errors = [stage for stage in errors if stage in CORE_STAGE_NAMES]
    overall_status = "failed" if core_errors else "completed"

    context.run_summary = {
        "stage": "integrated_run_summary",
        "status": overall_status,
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "safe_by_default": True,
        "allow_llm": allow_llm,
        "simulate_human_approval": simulate_human_approval,
        "allow_persist_supported": False,
        "processed_assets_modified": False,
        "automatic_ingestion_performed": False,
        "real_sensor_connected": False,
        "neo4j_or_vector_db_started": False,
        "completed_stages": completed + (["integrated_run_summary"] if overall_status == "completed" else []),
        "skipped_stages": skipped,
        "degraded_stages": degraded,
        "error_stages": errors,
        "missing_stage_statuses": missing_stage_statuses,
        "final_status": final_response.get("final_status"),
        "final_response_allowed": final_response.get("final_response_allowed"),
        "hitl_status": hitl_result.get("status"),
        "llm_used": llm.get("status") == "ok",
        "fallback_to_deterministic_response": _as_dict(context.final_display).get("fallback_used"),
        "evidence_bundle_count": len(context.evidence_bundles),
        "citation_coverage": context.citation_audit.get("citation_coverage"),
        "warnings": sorted(set(context.warnings)),
    }

    _record_stage(
        context,
        stage="integrated_run_summary",
        status=overall_status,
        summary="Integrated walkthrough summary generated.",
        warnings=context.run_summary["warnings"],
        input_keys=["stage_statuses", "final_display"],
        output_keys=_dict_keys(context.run_summary),
    )


def run_integrated_context(
    *,
    scenario: str | None = None,
    allow_llm: bool = False,
    simulate_human_approval: bool = False,
) -> PrototypeRunContext:
    context = PrototypeRunContext(scenario_input=(scenario or DEFAULT_SCENARIO).strip())

    _record_stage(
        context,
        stage="scenario_input",
        status="completed",
        summary="Scenario input accepted for demo-only integrated walkthrough.",
        output_keys=["scenario_input"],
    )

    try:
        behavior_payload = run_behavior_demo(context.scenario_input)
        context.behavior_payload = behavior_payload
    except Exception as exc:
        _record_error(context, stage="structured_incident", exc=exc)
        _finalize_run_summary(context, allow_llm=allow_llm, simulate_human_approval=simulate_human_approval)
        return context

    context.structured_incident = _as_dict(behavior_payload.get("structured_incident"))
    _record_stage(
        context,
        stage="structured_incident",
        status="completed" if context.structured_incident else "degraded",
        summary="Scenario parsed into structured incident.",
        input_keys=["scenario_input"],
        output_keys=_dict_keys(context.structured_incident),
    )

    rule_matches_payload = _as_dict(behavior_payload.get("rule_matches"))
    context.matched_rules = _extract_matches(rule_matches_payload)
    _record_stage(
        context,
        stage="rule_matching",
        status=_status_for_count(len(context.matched_rules)),
        summary=f"Matched {len(context.matched_rules)} rule(s).",
        input_keys=["structured_incident"],
        output_keys=["matched_rules"],
        warnings=[] if context.matched_rules else ["No local rules were matched for this scenario."],
    )

    evidence_payload = _as_dict(behavior_payload.get("evidence_results"))
    context.evidence_results = _extract_matches(evidence_payload)
    _record_stage(
        context,
        stage="evidence_retrieval",
        status=_status_for_count(len(context.evidence_results)),
        summary=f"Retrieved {len(context.evidence_results)} evidence chunk(s).",
        input_keys=["structured_incident"],
        output_keys=["evidence_results"],
        warnings=[] if context.evidence_results else ["No local evidence chunks were retrieved for this scenario."],
    )

    context.dynamic_state_results = _as_dict(behavior_payload.get("tool_results"))
    dynamic_tool_outputs = _as_dict(context.dynamic_state_results.get("tool_results"))
    _record_stage(
        context,
        stage="dynamic_state",
        status="completed" if dynamic_tool_outputs else "degraded",
        summary=f"Dynamic state query returned {len(dynamic_tool_outputs)} tool output group(s).",
        input_keys=["structured_incident", "tool_queries"],
        output_keys=_dict_keys(context.dynamic_state_results),
        warnings=[] if dynamic_tool_outputs else ["Dynamic state tools returned no grouped outputs."],
    )

    try:
        context.risk_assessment = run_risk_confidence_assessment(behavior_payload)
        _record_stage(
            context,
            stage="risk_confidence",
            status="completed",
            summary=(
                "Risk/confidence assessment completed with "
                f"decision_gate={context.risk_assessment.get('decision_gate')}"
            ),
            input_keys=["structured_incident", "matched_rules", "evidence_results", "dynamic_state_results"],
            output_keys=_dict_keys(context.risk_assessment),
        )
    except Exception as exc:
        _record_error(context, stage="risk_confidence", exc=exc)
        _finalize_run_summary(context, allow_llm=allow_llm, simulate_human_approval=simulate_human_approval)
        return context

    try:
        context.agent_output = run_agent_brain_with_mode(
            behavior_payload,
            mode="rule_based",
            enable_llm=False,
        )
        _record_stage(
            context,
            stage="agent_brain",
            status="completed",
            summary=(
                f"Agent Brain produced {len(_as_list(context.agent_output.get('candidate_actions')))} "
                f"candidate action(s), {len(_as_list(context.agent_output.get('blocked_actions')))} blocked action(s)."
            ),
            input_keys=["behavior_payload"],
            output_keys=_dict_keys(context.agent_output),
        )
    except Exception as exc:
        _record_error(context, stage="agent_brain", exc=exc)
        _finalize_run_summary(context, allow_llm=allow_llm, simulate_human_approval=simulate_human_approval)
        return context

    try:
        graph_trace_result = build_graph_traces(max_traces=120)
        context.graph_trace_result = graph_trace_result
        bundle_payload = build_evidence_bundles(
            agent_brain=_as_dict(context.agent_output),
            structured_incident=context.structured_incident,
            rule_matches=rule_matches_payload,
            evidence_results=evidence_payload,
            graph_traces=_as_list(graph_trace_result.get("traces")),
        )
        context.evidence_bundles = _as_list(bundle_payload.get("bundles"))
        context.citation_audit = _as_dict(bundle_payload.get("citation_audit"))
        _record_stage(
            context,
            stage="evidence_bundle",
            status="completed" if context.evidence_bundles else "degraded",
            summary=(
                f"Built {len(context.evidence_bundles)} evidence bundle(s); "
                f"citation_coverage={context.citation_audit.get('citation_coverage')}"
            ),
            input_keys=["agent_output", "matched_rules", "evidence_results", "graph_traces"],
            output_keys=["evidence_bundles", "citation_audit"],
            warnings=[] if context.evidence_bundles else ["No action-level evidence bundles were produced."],
        )
    except Exception as exc:
        _record_error(context, stage="evidence_bundle", exc=exc)
        _finalize_run_summary(context, allow_llm=allow_llm, simulate_human_approval=simulate_human_approval)
        return context

    try:
        context.response_composer_output = compose_response(
            _as_dict(context.agent_output),
            input_text=context.scenario_input,
        )
    except Exception as exc:
        context.response_composer_output = {
            "stage": "response_composer_adapter",
            "status": "degraded",
            "reason": str(exc),
        }
        context.warnings.append(
            "Response composer adapter degraded; final response may have less structured briefing context."
        )

    try:
        context.safety_result = run_safety_checker(_as_dict(context.agent_output))
        _record_stage(
            context,
            stage="safety_checker",
            status="completed",
            summary=f"Safety Checker status={context.safety_result.get('status')}.",
            input_keys=["agent_output"],
            output_keys=_dict_keys(context.safety_result),
        )
    except Exception as exc:
        _record_error(context, stage="safety_checker", exc=exc)
        _finalize_run_summary(context, allow_llm=allow_llm, simulate_human_approval=simulate_human_approval)
        return context

    try:
        human_responses = _build_human_responses(
            context.safety_result,
            simulate_human_approval=simulate_human_approval,
        )
        context.hitl_result = run_human_in_the_loop(
            _as_dict(context.safety_result),
            human_responses=human_responses,
        )
        _record_stage(
            context,
            stage="hitl",
            status="completed",
            summary=f"HITL gate status={context.hitl_result.get('status')}.",
            input_keys=["safety_result", "simulate_human_approval"],
            output_keys=_dict_keys(context.hitl_result),
            warnings=(
                []
                if simulate_human_approval
                else ["Human approval was not simulated; final response may remain pending."]
            ),
        )
    except Exception as exc:
        _record_error(context, stage="hitl", exc=exc)
        _finalize_run_summary(context, allow_llm=allow_llm, simulate_human_approval=simulate_human_approval)
        return context

    try:
        final_payload = {
            "input": context.scenario_input,
            "behavior": behavior_payload,
            "agent_brain": context.agent_output,
            "response_composer": context.response_composer_output,
            "safety_checker": context.safety_result,
            "human_in_the_loop": context.hitl_result,
        }
        context.deterministic_final_response = compose_final_response(
            final_payload,
            input_text=context.scenario_input,
        )
        _record_stage(
            context,
            stage="deterministic_final_response",
            status="completed",
            summary=(
                "Deterministic final response composed with "
                f"final_status={context.deterministic_final_response.get('final_status')}"
            ),
            input_keys=["response_composer_output", "safety_result", "hitl_result"],
            output_keys=_dict_keys(context.deterministic_final_response),
        )
    except Exception as exc:
        _record_error(context, stage="deterministic_final_response", exc=exc)
        _finalize_run_summary(context, allow_llm=allow_llm, simulate_human_approval=simulate_human_approval)
        return context

    llm_pipeline_payload = {
        "input": context.scenario_input,
        "behavior": behavior_payload,
        "agent_brain": context.agent_output,
        "response_composer": context.response_composer_output,
        "safety_checker": context.safety_result,
        "human_in_the_loop": context.hitl_result,
        "final_response_composer": context.deterministic_final_response,
    }

    if not allow_llm:
        context.llm_briefing = {
            "stage": "constrained_llm_briefing_v1",
            "status": "skipped",
            "reason": "LLM disabled by default. Re-run with --allow-llm to enable optional briefing.",
            "content": None,
            "llm_used": False,
        }
        context.output_safety_result = {
            "stage": "llm_output_safety_v1",
            "status": "skipped",
            "reason": "No LLM text was generated.",
            "passed": None,
        }
        _record_stage(
            context,
            stage="llm_briefing",
            status="skipped",
            summary="Optional constrained LLM briefing skipped by default.",
            input_keys=["deterministic_final_response"],
            output_keys=_dict_keys(context.llm_briefing),
            reason=context.llm_briefing["reason"],
        )
        _record_stage(
            context,
            stage="output_safety",
            status="skipped",
            summary="Output Safety Checker skipped because no LLM text was generated.",
            input_keys=["llm_briefing"],
            output_keys=_dict_keys(context.output_safety_result),
            reason=context.output_safety_result["reason"],
        )
    else:
        context.llm_briefing = maybe_generate_llm_briefing(
            llm_pipeline_payload,
            enabled=True,
            output_language="zh-CN",
        )
        llm_status = str(context.llm_briefing.get("status") or "unknown")
        _record_stage(
            context,
            stage="llm_briefing",
            status="completed" if llm_status == "ok" else "degraded",
            summary=f"Optional constrained LLM briefing status={llm_status}.",
            input_keys=["deterministic_final_response"],
            output_keys=_dict_keys(context.llm_briefing),
            warnings=[] if llm_status == "ok" else ["LLM briefing unavailable or blocked; deterministic fallback remains available."],
        )
        context.output_safety_result = _as_dict(context.llm_briefing.get("output_safety")) or {
            "stage": "llm_output_safety_v1",
            "status": "skipped",
            "reason": "No successful LLM output required output safety checking.",
            "passed": None,
        }
        output_safety_status = str(context.output_safety_result.get("status") or "unknown")
        _record_stage(
            context,
            stage="output_safety",
            status="completed" if output_safety_status in {"pass", "blocked"} else "skipped",
            summary=f"Output Safety Checker status={output_safety_status}.",
            input_keys=["llm_briefing"],
            output_keys=_dict_keys(context.output_safety_result),
        )

    context.final_display = _build_final_display(context)
    _record_stage(
        context,
        stage="final_display",
        status=str(context.final_display.get("status") or "completed"),
        summary=str(context.final_display.get("summary") or "Final display prepared."),
        input_keys=["deterministic_final_response", "llm_briefing", "output_safety_result"],
        output_keys=_dict_keys(context.final_display),
    )

    _finalize_run_summary(context, allow_llm=allow_llm, simulate_human_approval=simulate_human_approval)
    return context


def context_to_dict(context: PrototypeRunContext) -> dict[str, Any]:
    payload = asdict(context)
    payload["stage"] = "integrated_prototype_walkthrough_v1"
    payload["research_demo_only"] = True
    payload["real_world_execution_allowed"] = False
    payload["safe_by_default"] = True
    return payload


def build_compact_output(context: PrototypeRunContext) -> dict[str, Any]:
    final_display = _as_dict(context.final_display)
    final_response = _as_dict(context.deterministic_final_response)
    hitl_result = _as_dict(context.hitl_result)
    llm = _as_dict(context.llm_briefing)
    display_text = str(final_display.get("display_text") or "")
    final_display_summary = display_text[:600]
    if len(display_text) > 600:
        final_display_summary += "..."

    return {
        "stage": "integrated_prototype_walkthrough_v1",
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "safe_by_default": True,
        "scenario": context.scenario_input,
        "completed_stages": context.run_summary.get("completed_stages", []),
        "skipped_stages": context.run_summary.get("skipped_stages", []),
        "degraded_stages": context.run_summary.get("degraded_stages", []),
        "error_stages": context.run_summary.get("error_stages", []),
        "warnings": context.run_summary.get("warnings", []),
        "final_status": final_response.get("final_status"),
        "final_response_allowed": final_response.get("final_response_allowed"),
        "final_display_summary": final_display_summary,
        "evidence_bundle_count": len(context.evidence_bundles),
        "citation_coverage": context.citation_audit.get("citation_coverage"),
        "hitl_status": hitl_result.get("status"),
        "llm_used": llm.get("status") == "ok",
        "processed_assets_modified": False,
        "stage_statuses": context.stage_statuses,
    }


def run_integrated_walkthrough(
    *,
    scenario: str | None = None,
    allow_llm: bool = False,
    simulate_human_approval: bool = False,
    full_json: bool = False,
) -> dict[str, Any]:
    context = run_integrated_context(
        scenario=scenario,
        allow_llm=allow_llm,
        simulate_human_approval=simulate_human_approval,
    )
    return context_to_dict(context) if full_json else build_compact_output(context)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Safe-by-default integrated end-to-end walkthrough for the "
            "fire-agent-demo research prototype."
        )
    )
    parser.add_argument("--scenario", default=None, help="Scenario text for the integrated walkthrough.")
    parser.add_argument("--compact", action="store_true", default=True, help="Print compact JSON output. Enabled by default.")
    parser.add_argument("--full-json", action="store_true", help="Print the complete PrototypeRunContext trace.")
    parser.add_argument("--allow-llm", action="store_true", help="Explicitly allow optional constrained LLM briefing.")
    parser.add_argument(
        "--simulate-human-approval",
        action="store_true",
        help="Approve required confirmations in controlled demo mode only.",
    )
    parser.add_argument(
        "--allow-persist",
        action="store_true",
        help="Rejected in v1. Integrated walkthrough does not support persist.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.allow_persist:
        print(
            json.dumps(
                {
                    "stage": "integrated_prototype_walkthrough_v1",
                    "status": "blocked",
                    "reason": "--allow-persist is not supported by integrated walkthrough v1.",
                    "processed_assets_modified": False,
                    "real_world_execution_allowed": False,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        raise SystemExit(2)

    payload = run_integrated_walkthrough(
        scenario=args.scenario,
        allow_llm=args.allow_llm,
        simulate_human_approval=args.simulate_human_approval,
        full_json=args.full_json,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))

    run_summary = _as_dict(payload.get("run_summary")) or payload
    if run_summary.get("status") == "failed" or payload.get("error_stages"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
