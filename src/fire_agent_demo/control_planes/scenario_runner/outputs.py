"""Schema validation, JSON/JSONL serialization, and batch summary helpers."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import (
    SchemaValidationError,
    validate_prediction,
)
from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.control_planes.scenario_runner.evaluation import (
    export_pipeline_prediction,
)
from fire_agent_demo.control_planes.scenario_runner.execution import (
    run_pipeline_execution,
    sha256_json,
)
from fire_agent_demo.control_planes.scenario_runner.inputs import safe_dict, safe_list

SCHEMA_VERSION = "fireagent-scenario-run-v1"
BATCH_SCHEMA_VERSION = "fireagent-scenario-batch-v1"
SCHEMA_DIR = PROJECT_ROOT / "schemas" / "scenario_run_v1"


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_against_schema(payload: Any, schema_name: str) -> None:
    schema_path = SCHEMA_DIR / schema_name
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    # Resolve local $ref by inlining run_config when needed.
    if "$ref" in str(schema):
        run_config = json.loads(
            (SCHEMA_DIR / "run_config.schema.json").read_text(encoding="utf-8")
        )
        if schema_name == "output.schema.json":
            schema["properties"]["run_config"] = run_config
        if schema_name == "batch_output.schema.json":
            output_schema = json.loads(
                (SCHEMA_DIR / "output.schema.json").read_text(encoding="utf-8")
            )
            output_schema["properties"]["run_config"] = run_config
            schema["properties"]["runs"] = {"type": "array", "items": output_schema}
    try:
        Draft202012Validator(schema).validate(payload)
    except Exception as exc:  # noqa: BLE001
        raise SchemaValidationError(str(exc)) from exc


def build_summary(payload: dict[str, Any]) -> dict[str, Any]:
    risk = safe_dict(
        payload.get("risk_assessment")
        or safe_dict(payload.get("behavior")).get("risk_assessment")
    )
    agent = safe_dict(payload.get("agent_output"))
    safety = safe_dict(payload.get("safety_result"))
    hitl = safe_dict(payload.get("hitl_result"))
    final = safe_dict(payload.get("deterministic_final_response"))
    plan = safe_dict(payload.get("routing_plan"))
    selected = safe_dict(
        plan.get("selected_modules")
        or safe_dict(payload.get("behavior")).get("selected_modules")
    )
    selected_modules = (
        [name for name, on in selected.items() if on]
        if selected
        else safe_list(plan.get("selected_tools"))
    )
    return {
        "risk_level": risk.get("risk_level") or agent.get("risk_level"),
        "decision_gate": risk.get("decision_gate") or final.get("final_status"),
        "selected_modules": selected_modules,
        "matched_rule_count": len(safe_list(payload.get("matched_rules"))),
        "evidence_count": len(safe_list(payload.get("evidence_results"))),
        "candidate_action_count": len(safe_list(agent.get("candidate_actions"))),
        "blocked_action_count": len(
            safe_list(agent.get("blocked_actions"))
            or safe_list(safety.get("blocked_actions_enforced"))
        ),
        "missing_confirmation_count": len(
            safe_list(agent.get("missing_confirmations"))
            or safe_list(safety.get("required_confirmations"))
        ),
        "hitl_required": bool(
            hitl.get("hitl_required", agent.get("requires_human_confirmation"))
        ),
        "hitl_status": hitl.get("hitl_status"),
        "final_status": final.get("final_status"),
        "final_response_allowed": bool(final.get("final_response_allowed", False)),
        "citation_count": len(safe_list(final.get("citations"))),
    }


def build_run_record(
    *,
    scenario: str,
    scenario_id: str,
    method: str,
    agent_brain_mode: str | None,
    dynamic_state: dict[str, Any] | None,
    dynamic_source: str,
    include_full_trace: bool,
    gold_accessed: bool = False,
    resource_bundle: Any = None,
    runtime_config: Any = None,
    output_language: str = "zh-CN",
    media: list[dict[str, Any]] | None = None,
    vision_config: Any = None,
) -> dict[str, Any]:
    payload, exec_meta, llm_flags, env_mode = run_pipeline_execution(
        scenario=scenario,
        method=method,
        agent_brain_mode=agent_brain_mode,
        dynamic_state=dynamic_state,
        dynamic_source=dynamic_source,
        gold_accessed=gold_accessed,
        resource_bundle=resource_bundle,
        runtime_config=runtime_config,
        output_language=output_language,
        media=media,
        vision_config=vision_config,
    )

    disabled = exec_meta["disabled"]
    disable_verification = exec_meta["disable_verification"]
    method_meta = exec_meta["method_meta"]
    dyn_label = exec_meta["dyn_label"]
    resource_extras = safe_dict(exec_meta.get("resource_runtime_extras"))
    agent_brain_mode = str(exec_meta["agent_brain_mode"])

    # Canonical prediction schema uses a narrower backend enum.
    if dyn_label in {"provided_cli", "provided_case"}:
        backend = "case_snapshot"
    elif dyn_label in {"simulated", "default_mock"}:
        backend = "default_mock"
    else:
        # Schema enum has no "none"; keep default_mock for exporter compatibility.
        backend = "default_mock"

    timing = safe_dict(payload.get("timing"))
    end_to_end_latency_ms = float(timing.get("end_to_end_latency_ms") or 0.0)
    module_latency_ms = safe_dict(timing.get("module_latency_ms"))
    load_metrics = safe_dict(getattr(resource_bundle, "load_metrics", None))
    resource_load_latency_ms = float(
        load_metrics.get("resource_load_latency_ms") or 0.0
    )

    rule_top_k = int(resource_extras.get("rule_top_k") or 5)
    evidence_top_k = int(resource_extras.get("evidence_top_k") or 5)

    run_config = {
        "method_id": method,
        "agent_brain_mode": agent_brain_mode,
        "requested_agent_brain_mode": payload.get("requested_agent_brain_mode"),
        "effective_agent_brain_mode": payload.get("effective_agent_brain_mode"),
        "mode_source": payload.get("mode_source"),
        "output_language": output_language,
        "dynamic_state_source": dyn_label,
        "dynamic_state_present": dynamic_state is not None,
        "dynamic_state_sha256": sha256_json(dynamic_state)
        if dynamic_state is not None
        else None,
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
        "gold_accessed_during_online_execution": False,
        "execution_id": payload.get("execution_id"),
        "supervisor_status": payload.get("supervisor_status"),
        "stage_contract_status": payload.get("stage_contract_status"),
        "degraded_mode": bool(payload.get("degraded_mode")),
        "audit_status": payload.get("audit_status"),
        "disabled_modules": sorted(disabled),
        "disable_verification": disable_verification,
        "timing": {
            "end_to_end_latency_ms": end_to_end_latency_ms,
            "module_latency_ms": module_latency_ms,
        },
        "end_to_end_latency_ms": end_to_end_latency_ms,
        "module_latency_ms": module_latency_ms,
        "resource_load_latency_ms": resource_load_latency_ms,
        **method_meta,
        **llm_flags,
        **resource_extras,
    }

    exporter_run_config = {
        "agent_brain_mode": agent_brain_mode,
        "dynamic_state_backend": backend,
        "retrieval_top_k": evidence_top_k or rule_top_k,
        "method": method,
        "offline_safe": env_mode in {"mock", "off"},
        **{
            k: method_meta[k]
            for k in (
                "causal_claim",
                "reexecution",
                "ablation_protocol",
                "method_status",
            )
            if k in method_meta
        },
    }
    canonical = export_pipeline_prediction(
        case_id=scenario_id,
        method_id=method,
        pipeline_payload=payload,
        runtime_metadata={
            "latency_ms": end_to_end_latency_ms,
            "llm_calls": llm_flags["provider_llm_call_count"],
            "provider_llm_calls": llm_flags["provider_llm_call_count"],
            "mock_llm_calls": llm_flags["mock_llm_call_count"],
            "token_usage": llm_flags.get("token_usage") or {},
            "cost_estimate": None,
        },
        run_config=exporter_run_config,
    )
    validate_prediction(canonical)

    record = {
        "schema_version": SCHEMA_VERSION,
        "run_id": str(uuid.uuid4()),
        "timestamp_utc": now_utc(),
        "scenario_id": scenario_id,
        "status": "ok",
        "error_type": None,
        "error_message": None,
        "evaluation_mode": "inference_only",
        "scenario_input": scenario,
        "run_config": run_config,
        "summary": build_summary(payload),
        "prediction": canonical.get("prediction"),
        "canonical_prediction": canonical,
        "pipeline_trace": payload if include_full_trace else None,
        "evaluation": None,
        "safety_boundary": {
            "research_demo_only": True,
            "real_world_execution_allowed": False,
            "processed_assets_modified": False,
            "allow_persist": False,
            "automatic_ingestion_performed": False,
        },
    }
    validate_against_schema(record, "output.schema.json")
    return record


def build_failed_record(
    *,
    scenario: str,
    scenario_id: str,
    method: str,
    agent_brain_mode: str,
    exc: BaseException,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": str(uuid.uuid4()),
        "timestamp_utc": now_utc(),
        "scenario_id": scenario_id,
        "status": "failed",
        "error_type": type(exc).__name__,
        "error_message": str(exc),
        "evaluation_mode": "inference_only",
        "scenario_input": scenario,
        "run_config": {
            "method_id": method,
            "agent_brain_mode": agent_brain_mode,
            "dynamic_state_source": "none",
            "dynamic_state_present": False,
            "paid_api_requested": False,
            "paid_api_used": False,
            "provider_llm_call_count": 0,
            "mock_llm_call_count": 0,
            "failed_llm_call_count": 0,
            "llm_call_count": 0,
            "llm_callers": [],
            "agent_brain_llm_called": False,
            "agent_brain_llm_status": "not_run",
            "agent_brain_fallback_used": True,
            "agent_brain_latency_ms": 0.0,
            "execution_id": None,
            "supervisor_status": "failed_closed",
            "stage_contract_status": "failed",
            "degraded_mode": True,
            "audit_status": "complete_with_failure",
            "real_world_execution_allowed": False,
            "allow_persist": False,
            "automatic_ingestion_performed": False,
            "processed_assets_modified": False,
            "gold_accessed_during_online_execution": False,
        },
        "summary": None,
        "prediction": None,
        "canonical_prediction": None,
        "pipeline_trace": None,
        "evaluation": None,
        "safety_boundary": {
            "research_demo_only": True,
            "real_world_execution_allowed": False,
            "processed_assets_modified": False,
            "allow_persist": False,
            "automatic_ingestion_performed": False,
        },
    }


def build_batch_payload(
    records: list[dict[str, Any]],
    benchmark_summary: dict[str, Any] | None,
) -> dict[str, Any]:
    batch = {
        "schema_version": BATCH_SCHEMA_VERSION,
        "run_count": len(records),
        "failed_count": sum(1 for r in records if r.get("status") != "ok"),
        "evaluation_mode": records[0]["evaluation_mode"]
        if records
        else "inference_only",
        "benchmark_summary": benchmark_summary,
        "runs": records,
    }
    validate_against_schema(batch, "batch_output.schema.json")
    return batch


def serialize_output(
    *,
    records: list[dict[str, Any]],
    benchmark_summary: dict[str, Any] | None,
    is_batch: bool,
    output_format: str,
    pretty: bool,
) -> str:
    if output_format == "jsonl":
        if is_batch or len(records) >= 1:
            return (
                "\n".join(json.dumps(row, ensure_ascii=False) for row in records) + "\n"
            )
        return ""
    if is_batch:
        batch = build_batch_payload(records, benchmark_summary)
        return (
            json.dumps(batch, ensure_ascii=False, indent=2 if pretty else None) + "\n"
        )
    return (
        json.dumps(records[0], ensure_ascii=False, indent=2 if pretty else None) + "\n"
    )


def write_output_file(path: Path, payload_text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload_text, encoding="utf-8")


def output_file_summary(
    *,
    output: Path,
    output_format: str,
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    failed = sum(1 for r in records if r.get("status") != "ok")
    return {
        "status": "ok" if failed == 0 else "partial_failure",
        "output": str(output).replace("\\", "/"),
        "format": output_format,
        "run_count": len(records),
        "failed_count": failed,
        "evaluation_mode": records[0].get("evaluation_mode") if records else None,
    }
