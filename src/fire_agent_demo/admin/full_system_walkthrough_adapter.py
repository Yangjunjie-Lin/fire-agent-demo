from __future__ import annotations

from typing import Any


MAX_SCENARIO_PREVIEW_CHARS = 120
MAX_DEFERRED_SCOPE_ITEMS = 30

FULL_SYSTEM_WARNING = (
    "This is an admin full-system walkthrough for research demo presentation only. "
    "It does not authorize real-world emergency execution, run production dispatch, "
    "perform offline ingestion, execute benchmark evaluation, or modify processed assets."
)

BASE_DEFERRED_SCOPE = [
    "real_world_emergency_execution",
    "production_dispatch",
    "real_sensor_connection",
    "llm_decision_making",
    "offline_ingestion_execution",
    "crawler_or_scheduler_execution",
    "kg_or_graphrag_rebuild",
    "full_benchmark_execution",
    "scenario_matrix_execution",
    "ablation_execution",
    "experiment_database_write",
    "ui_server",
]


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _bool(value: Any) -> bool:
    return value is True


def _count_list(value: Any) -> int:
    return len(value) if isinstance(value, list) else 0


def _first_present(*values: Any) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


def _scenario_summary(scenario_text: str | None) -> dict[str, Any]:
    if not scenario_text:
        return {"available": False}

    text = str(scenario_text)
    # Keep the walkthrough summary safe for presentation: expose length and
    # bounded availability metadata, but do not duplicate raw scenario content.
    return {
        "available": True,
        "scenario_length": len(text),
        "scenario_preview": "[bounded scenario preview omitted]",
        "preview_char_limit": MAX_SCENARIO_PREVIEW_CHARS,
        "truncated": True,
    }


def _component_entry(
    result: dict[str, Any] | None,
    *,
    default_stage: str | None = None,
    default_status: str | None = None,
    default_mode: str | None = None,
) -> dict[str, Any]:
    payload = _as_dict(result)
    return {
        "available": bool(payload),
        "stage": payload.get("stage") or default_stage,
        "status": payload.get("status") or default_status,
        "mode": payload.get("mode") or default_mode,
    }


def _component_status_summary(
    *,
    online_result: dict[str, Any] | None,
    data_browser_result: dict[str, Any] | None,
    offline_knowledge_result: dict[str, Any] | None,
    evaluation_result: dict[str, Any] | None,
) -> dict[str, Any]:
    online = _as_dict(online_result)
    online_run_summary = _as_dict(online.get("run_summary"))
    return {
        "online_incident_flow": {
            "available": bool(online),
            "stage": "admin_online_incident_flow_v1" if online else None,
            "status": online_run_summary.get("status") or ("completed" if online else None),
            "mode": "run" if online else None,
        },
        "data_browser": _component_entry(
            data_browser_result,
            default_stage="admin_data_browser_readonly_v1",
            default_status="completed",
            default_mode="read_only",
        ),
        "offline_knowledge_flow": _component_entry(
            offline_knowledge_result,
            default_stage="admin_offline_knowledge_dryrun_v1",
            default_status="preview_only",
            default_mode="dry_run",
        ),
        "evaluation_ablation": _component_entry(
            evaluation_result,
            default_stage="admin_evaluation_preview_v1",
            default_status="preview_only",
            default_mode="preview",
        ),
    }


def _citation_coverage(context: dict[str, Any]) -> Any:
    citation_audit = _as_dict(context.get("citation_audit"))
    run_summary = _as_dict(context.get("run_summary"))
    if "citation_coverage" in citation_audit:
        return citation_audit.get("citation_coverage")
    return run_summary.get("citation_coverage")


def _online_flow_summary(online_result: dict[str, Any] | None) -> dict[str, Any]:
    context = _as_dict(online_result)
    if not context:
        return {"available": False}

    risk = _as_dict(context.get("risk_assessment"))
    run_summary = _as_dict(context.get("run_summary"))
    safety = _as_dict(context.get("safety_result"))
    hitl = _as_dict(context.get("hitl_result"))
    final = _as_dict(context.get("deterministic_final_response"))
    agent_output = _as_dict(context.get("agent_output"))
    dynamic_state = context.get("dynamic_state_results")
    return {
        "available": True,
        "risk_level": risk.get("risk_level") or run_summary.get("risk_level"),
        "decision_gate": risk.get("decision_gate"),
        "hitl_status": hitl.get("status") or run_summary.get("hitl_status"),
        "safety_status": safety.get("status"),
        "final_status": final.get("final_status") or run_summary.get("final_status"),
        "final_response_allowed": _first_present(
            final.get("final_response_allowed"),
            run_summary.get("final_response_allowed"),
        ),
        "matched_rule_count": _count_list(context.get("matched_rules")),
        "evidence_result_count": _count_list(context.get("evidence_results")),
        "evidence_bundle_count": _count_list(context.get("evidence_bundles"))
        or int(run_summary.get("evidence_bundle_count") or 0),
        "candidate_action_count": _count_list(agent_output.get("candidate_actions")),
        "blocked_action_count": _count_list(agent_output.get("blocked_actions")),
        "citation_coverage": _citation_coverage(context),
        "dynamic_state_present": bool(dynamic_state),
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "processed_assets_modified": False,
    }


def _hitl_summary(hitl_record: dict[str, Any] | None) -> dict[str, Any]:
    record = _as_dict(hitl_record)
    if not record:
        return {"available": False}

    approval_boundary = record.get("approval_boundary")
    return {
        "available": True,
        "admin_workflow_status": record.get("status"),
        "approval_boundary_present": bool(approval_boundary),
        "underlying_hitl_status": record.get("hitl_status"),
        "final_status": record.get("final_status"),
        "final_response_allowed": record.get("final_response_allowed"),
        "real_world_execution_authorized": False,
        "notes": [
            "Admin review state is for demo workflow only and does not authorize real-world emergency execution."
        ],
    }


def _data_browser_summary(data_browser_result: dict[str, Any] | None) -> dict[str, Any]:
    result = _as_dict(data_browser_result)
    summary = _as_dict(result.get("summary"))
    if not result and not summary:
        return {"available": False}

    links = _as_dict(summary.get("cross_module_links"))
    online_link = _as_dict(links.get("online_incident_flow"))
    offline_link = _as_dict(links.get("offline_knowledge_flow"))
    return {
        "available": True,
        "asset_group_count": len(_as_dict(summary.get("asset_groups"))),
        "cross_module_links_available": bool(links),
        "online_link_status": online_link.get("link_status"),
        "offline_link_status": offline_link.get("link_status"),
        "read_only": result.get("mode") == "read_only" or _bool(summary.get("read_only")),
        "processed_assets_modified": False,
    }


def _offline_knowledge_summary(offline_knowledge_result: dict[str, Any] | None) -> dict[str, Any]:
    result = _as_dict(offline_knowledge_result)
    summary = _as_dict(result.get("summary"))
    if not result and not summary:
        return {"available": False}

    source_registry = _as_dict(summary.get("source_registry_preview"))
    asset_readiness = _as_dict(summary.get("asset_readiness_summary"))
    pipeline = _as_dict(summary.get("pipeline_stage_preview"))
    return {
        "available": True,
        "dry_run_only": _bool(summary.get("dry_run_only")),
        "source_category_count": len(_as_list(source_registry.get("source_categories"))),
        "asset_path_count": len(asset_readiness),
        "pipeline_stage_count": len(_as_list(pipeline.get("stages"))),
        "review_gate_count": len(_as_list(summary.get("review_gates"))),
        "crawler_started": False,
        "scheduler_started": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
    }


def _versioned_summary_payload(evaluation_result: dict[str, Any] | None) -> dict[str, Any]:
    result = _as_dict(evaluation_result)
    summary = _as_dict(result.get("summary"))
    return _as_dict(summary.get("versioned_evaluation_summary"))


def _evaluation_summary(evaluation_result: dict[str, Any] | None) -> dict[str, Any]:
    result = _as_dict(evaluation_result)
    summary = _as_dict(result.get("summary"))
    if not result and not summary:
        return {"available": False}

    versioned = _versioned_summary_payload(evaluation_result)
    metric_group = _as_dict(versioned.get("metric_group_summary"))
    readiness = _as_dict(versioned.get("readiness_summary"))
    return {
        "available": True,
        "preview_only": True,
        "evaluation_executed": False,
        "scenario_matrix_executed": False,
        "ablation_executed": False,
        "experiment_database_written": False,
        "versioned_summary_available": bool(versioned),
        "combined_preview_metric_count": int(metric_group.get("combined_preview_metric_count") or 0),
        "combined_available_metric_count": int(metric_group.get("combined_available_metric_count") or 0),
        "combined_missing_metric_count": int(metric_group.get("combined_missing_metric_count") or 0),
        "ready_for_preview_report": _bool(readiness.get("ready_for_preview_report")),
        "ready_for_full_benchmark": False,
    }


def _versioned_evaluation_summary(evaluation_result: dict[str, Any] | None) -> dict[str, Any]:
    versioned = _versioned_summary_payload(evaluation_result)
    if not versioned:
        return {"available": False}

    readiness = _as_dict(versioned.get("readiness_summary"))
    metric_group = _as_dict(versioned.get("metric_group_summary"))
    return {
        "available": True,
        "stage": versioned.get("stage"),
        "summary_version": versioned.get("summary_version"),
        "schema_version": versioned.get("schema_version"),
        "ready_for_preview_report": _bool(readiness.get("ready_for_preview_report")),
        "ready_for_full_benchmark": False,
        "benchmark_metrics_executed": _bool(metric_group.get("benchmark_metrics_executed")),
    }


def _cross_module_link_summary(
    *,
    data_browser_result: dict[str, Any] | None,
    evaluation_result: dict[str, Any] | None,
) -> dict[str, Any]:
    data_summary = _as_dict(_as_dict(data_browser_result).get("summary"))
    data_links = _as_dict(data_summary.get("cross_module_links"))
    eval_summary = _as_dict(_as_dict(evaluation_result).get("summary"))
    eval_links = _as_dict(eval_summary.get("cross_module_links"))
    versioned = _as_dict(eval_summary.get("versioned_evaluation_summary"))
    return {
        "data_browser_links": {
            "online_incident_flow": _as_dict(data_links.get("online_incident_flow")).get("link_status"),
            "offline_knowledge_flow": _as_dict(data_links.get("offline_knowledge_flow")).get("link_status"),
        },
        "evaluation_links": {
            "online_incident_flow": _as_dict(eval_links.get("online_incident_flow")).get("link_status"),
            "offline_knowledge_flow": _as_dict(eval_links.get("offline_knowledge_flow")).get("link_status"),
        },
        "versioned_evaluation_summary_available": bool(versioned),
    }


def _safety_boundary_summary() -> dict[str, Any]:
    return {
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "llm_enabled": False,
        "allow_persist": False,
        "processed_assets_modified": False,
        "runtime_records_written_by_summary": False,
        "benchmark_execution_allowed": False,
        "scenario_matrix_execution_allowed": False,
        "ablation_execution_allowed": False,
        "offline_refresh_allowed": False,
        "crawler_or_scheduler_allowed": False,
        "automatic_ingestion_allowed": False,
        "real_world_action_authorized": False,
    }


def _readiness_summary(
    *,
    online_summary: dict[str, Any],
    data_browser_summary: dict[str, Any],
    offline_summary: dict[str, Any],
    evaluation_summary: dict[str, Any],
    versioned_summary: dict[str, Any],
) -> dict[str, Any]:
    availability = {
        "online_flow_available": _bool(online_summary.get("available")),
        "data_browser_available": _bool(data_browser_summary.get("available")),
        "offline_dry_run_available": _bool(offline_summary.get("available")),
        "evaluation_preview_available": _bool(evaluation_summary.get("available")),
        "versioned_evaluation_summary_available": _bool(versioned_summary.get("available")),
    }
    available_count = sum(1 for value in availability.values() if value)
    if available_count == len(availability):
        reason = "all_preview_components_available_for_demo_walkthrough"
    elif available_count:
        reason = "partial_preview_components_available"
    else:
        reason = "preview_components_not_available"

    return {
        "full_system_walkthrough_available": True,
        **availability,
        "ready_for_demo_presentation": available_count == len(availability),
        "ready_for_full_benchmark": False,
        "ready_for_real_world_operation": False,
        "reason": reason,
    }


def _deferred_scope() -> tuple[list[str], list[str]]:
    deferred = list(dict.fromkeys(BASE_DEFERRED_SCOPE))
    warnings: list[str] = []
    if len(deferred) > MAX_DEFERRED_SCOPE_ITEMS:
        warnings.append("deferred_scope_truncated")
    return deferred[:MAX_DEFERRED_SCOPE_ITEMS], warnings


def _warnings(readiness_summary: dict[str, Any], deferred_warnings: list[str]) -> list[str]:
    warnings = [FULL_SYSTEM_WARNING, *deferred_warnings]
    reason = readiness_summary.get("reason")
    if reason in {"partial_preview_components_available", "preview_components_not_available"}:
        warnings.append(str(reason))
    if not readiness_summary.get("ready_for_demo_presentation"):
        warnings.append("component_summary_missing")
    return list(dict.fromkeys(warnings))


def build_full_system_walkthrough_summary(
    *,
    scenario_text: str | None,
    online_result: dict[str, Any] | None,
    hitl_record: dict[str, Any] | None,
    data_browser_result: dict[str, Any] | None,
    offline_knowledge_result: dict[str, Any] | None,
    evaluation_result: dict[str, Any] | None,
) -> dict[str, Any]:
    component_summary = _component_status_summary(
        online_result=online_result,
        data_browser_result=data_browser_result,
        offline_knowledge_result=offline_knowledge_result,
        evaluation_result=evaluation_result,
    )
    online_summary = _online_flow_summary(online_result)
    hitl_summary = _hitl_summary(hitl_record)
    data_summary = _data_browser_summary(data_browser_result)
    offline_summary = _offline_knowledge_summary(offline_knowledge_result)
    eval_summary = _evaluation_summary(evaluation_result)
    versioned_summary = _versioned_evaluation_summary(evaluation_result)
    link_summary = _cross_module_link_summary(
        data_browser_result=data_browser_result,
        evaluation_result=evaluation_result,
    )
    readiness = _readiness_summary(
        online_summary=online_summary,
        data_browser_summary=data_summary,
        offline_summary=offline_summary,
        evaluation_summary=eval_summary,
        versioned_summary=versioned_summary,
    )
    deferred_scope, deferred_warnings = _deferred_scope()
    return {
        "stage": "admin_full_system_walkthrough_summary_v1",
        "walkthrough_version": "v1",
        "summary_type": "admin_full_system_walkthrough",
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "safe_by_default": True,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
        "raw_assets_modified": False,
        "interim_assets_modified": False,
        "writes_runtime": False,
        "runtime_records_written_by_summary": False,
        "writes_processed_assets": False,
        "evaluation_executed": False,
        "scenario_matrix_executed": False,
        "ablation_executed": False,
        "offline_refresh_executed": False,
        "crawler_started": False,
        "scheduler_started": False,
        "scenario_summary": _scenario_summary(scenario_text),
        "component_status_summary": component_summary,
        "online_flow_summary": online_summary,
        "hitl_summary": hitl_summary,
        "data_browser_summary": data_summary,
        "offline_knowledge_summary": offline_summary,
        "evaluation_summary": eval_summary,
        "versioned_evaluation_summary": versioned_summary,
        "cross_module_link_summary": link_summary,
        "safety_boundary_summary": _safety_boundary_summary(),
        "readiness_summary": readiness,
        "deferred_scope": deferred_scope,
        "warnings": _warnings(readiness, deferred_warnings),
    }
