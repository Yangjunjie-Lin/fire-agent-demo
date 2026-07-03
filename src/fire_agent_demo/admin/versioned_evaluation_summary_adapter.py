from __future__ import annotations

from typing import Any


MAX_DEFERRED_SCOPE_ITEMS = 30
MAX_DEFERRED_SCOPE_ITEM_CHARS = 120
SUMMARY_WARNING = (
    "This is a versioned admin evaluation summary for preview reporting only. It does not execute benchmark "
    "evaluation, scenario matrix, ablation, offline refresh, ingestion, crawlers, LLM reasoning, or real-world actions."
)
SUMMARY_DEFERRED_SCOPE = (
    "full_benchmark_execution",
    "scenario_matrix_execution",
    "ablation_execution",
    "multi_run_aggregate_evaluation",
    "experiment_database_write",
    "report_directory_database_creation",
    "statistical_comparison_across_runs",
    "production_evaluation_dashboard",
)
ALLOWED_OFFLINE_MISSING_INPUTS = {
    "source_categories",
    "asset_readiness_summary",
    "pipeline_stages",
    "review_gates",
    "deferred_scope",
}


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _bool(value: Any) -> bool:
    return value is True


def _safe_label_list(value: Any, *, allowed_values: set[str] | None = None) -> list[str]:
    labels: list[str] = []
    for item in _as_list(value):
        if not isinstance(item, str):
            continue
        if allowed_values is not None and item not in allowed_values:
            continue
        labels.append(item)
    return labels


def _metric_counts(metric_preview: dict[str, Any]) -> dict[str, int]:
    metrics = [metric for metric in _as_list(metric_preview.get("metrics")) if isinstance(metric, dict)]
    available_count = sum(1 for metric in metrics if metric.get("available") is True)
    return {
        "metric_count": len(metrics),
        "available_metric_count": available_count,
        "missing_metric_count": len(metrics) - available_count,
    }


def _source_link_summary(
    *,
    evaluation_preview: dict[str, Any],
    online_evaluation_link: dict[str, Any],
    offline_evaluation_link: dict[str, Any],
) -> dict[str, Any]:
    online_stage = online_evaluation_link.get("stage")
    offline_stage = offline_evaluation_link.get("stage")
    return {
        "evaluation_preview_stage": evaluation_preview.get("stage"),
        "online_link_stage": online_stage,
        "offline_link_stage": offline_stage,
        "online_link_available": online_stage == "admin_online_evaluation_link_v1",
        "offline_link_available": offline_stage == "admin_offline_evaluation_link_v1",
        "cross_module_links_required": ["online_incident_flow", "offline_knowledge_flow"],
    }


def _online_preview_summary(online_evaluation_link: dict[str, Any]) -> dict[str, Any]:
    metric_preview = _as_dict(online_evaluation_link.get("online_metric_preview"))
    readiness = _as_dict(online_evaluation_link.get("evaluation_readiness"))
    counts = _metric_counts(metric_preview)
    return {
        "available": _bool(metric_preview.get("available")),
        "link_status": online_evaluation_link.get("link_status"),
        "metric_binding_status": online_evaluation_link.get("metric_binding_status"),
        **counts,
        "ready_for_preview_metric_binding": _bool(readiness.get("ready_for_preview_metric_binding")),
        "ready_for_full_benchmark": False,
    }


def _offline_preview_summary(offline_evaluation_link: dict[str, Any]) -> dict[str, Any]:
    metric_preview = _as_dict(offline_evaluation_link.get("knowledge_asset_metric_preview"))
    readiness = _as_dict(offline_evaluation_link.get("evaluation_readiness"))
    counts = _metric_counts(metric_preview)
    warning_count = offline_evaluation_link.get("warning_count")
    if not isinstance(warning_count, int):
        warning_count = offline_evaluation_link.get("source_warning_count")
    return {
        "available": _bool(metric_preview.get("available")),
        "link_status": offline_evaluation_link.get("link_status"),
        "evaluation_binding_status": offline_evaluation_link.get("evaluation_binding_status"),
        **counts,
        "missing_evaluation_input_count": len(_as_list(offline_evaluation_link.get("missing_evaluation_inputs"))),
        "warning_count": warning_count if isinstance(warning_count, int) else 0,
        "ready_for_preview_metric_binding": _bool(readiness.get("ready_for_preview_metric_binding")),
        "ready_for_full_benchmark": False,
    }


def _metric_group_summary(
    online_preview_summary: dict[str, Any],
    offline_preview_summary: dict[str, Any],
) -> dict[str, Any]:
    online_group = {
        "group_available": _bool(online_preview_summary.get("available")),
        "metric_count": int(online_preview_summary.get("metric_count") or 0),
        "available_metric_count": int(online_preview_summary.get("available_metric_count") or 0),
        "missing_metric_count": int(online_preview_summary.get("missing_metric_count") or 0),
    }
    offline_group = {
        "group_available": _bool(offline_preview_summary.get("available")),
        "metric_count": int(offline_preview_summary.get("metric_count") or 0),
        "available_metric_count": int(offline_preview_summary.get("available_metric_count") or 0),
        "missing_metric_count": int(offline_preview_summary.get("missing_metric_count") or 0),
    }
    return {
        "online_incident_metrics": online_group,
        "offline_knowledge_metrics": offline_group,
        "combined_preview_metric_count": online_group["metric_count"] + offline_group["metric_count"],
        "combined_available_metric_count": online_group["available_metric_count"] + offline_group["available_metric_count"],
        "combined_missing_metric_count": online_group["missing_metric_count"] + offline_group["missing_metric_count"],
        "benchmark_metric_count": 0,
        "benchmark_metrics_executed": False,
    }


def _readiness_summary(online_preview_summary: dict[str, Any], offline_preview_summary: dict[str, Any]) -> dict[str, Any]:
    online_ready = _bool(online_preview_summary.get("ready_for_preview_metric_binding"))
    offline_ready = _bool(offline_preview_summary.get("ready_for_preview_metric_binding"))
    if online_ready and offline_ready:
        reason = "online_and_offline_preview_metrics_available"
    elif online_ready:
        reason = "online_preview_only"
    elif offline_ready:
        reason = "offline_preview_only"
    else:
        reason = "preview_inputs_not_available"
    return {
        "ready_for_preview_report": online_ready or offline_ready,
        "ready_for_full_benchmark": False,
        "ready_for_ablation": False,
        "ready_for_scenario_matrix": False,
        "online_preview_ready": online_ready,
        "offline_preview_ready": offline_ready,
        "requires_online_context_for_incident_metrics": True,
        "requires_offline_dry_run_for_knowledge_metrics": True,
        "requires_human_review_for_full_evaluation": True,
        "requires_explicit_approval_for_asset_writes": True,
        "reason": reason,
    }


def _safety_boundary_summary() -> dict[str, Any]:
    return {
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "llm_enabled": False,
        "processed_assets_modified": False,
        "runtime_records_written_by_summary": False,
        "benchmark_execution_allowed": False,
        "scenario_matrix_execution_allowed": False,
        "ablation_execution_allowed": False,
        "offline_refresh_allowed": False,
        "crawler_or_scheduler_allowed": False,
        "automatic_ingestion_allowed": False,
    }


def _missing_inputs_summary(
    online_evaluation_link: dict[str, Any],
    offline_evaluation_link: dict[str, Any],
) -> dict[str, Any]:
    online_missing = _safe_label_list(online_evaluation_link.get("missing_metric_inputs"))
    offline_missing_metrics = _safe_label_list(offline_evaluation_link.get("missing_metric_inputs"))
    offline_missing_inputs = _safe_label_list(
        offline_evaluation_link.get("missing_evaluation_inputs"),
        allowed_values=ALLOWED_OFFLINE_MISSING_INPUTS,
    )
    return {
        "online_missing_metric_inputs": online_missing,
        "offline_missing_metric_inputs": offline_missing_metrics,
        "offline_missing_evaluation_inputs": offline_missing_inputs,
        "online_missing_metric_count": len(online_missing),
        "offline_missing_metric_count": len(offline_missing_metrics),
        "offline_missing_evaluation_input_count": len(offline_missing_inputs),
    }


def _safe_deferred_scope_item(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    if not value or len(value) > MAX_DEFERRED_SCOPE_ITEM_CHARS:
        return None
    if "/" in value or "\\" in value:
        return None
    return value


def _combined_deferred_scope(
    *,
    evaluation_preview: dict[str, Any],
    online_evaluation_link: dict[str, Any],
    offline_evaluation_link: dict[str, Any],
) -> tuple[list[str], list[str]]:
    combined: list[str] = []
    warnings: list[str] = []
    raw_items = (
        list(SUMMARY_DEFERRED_SCOPE)
        + _as_list(evaluation_preview.get("deferred_scope"))
        + _as_list(online_evaluation_link.get("deferred_scope"))
        + _as_list(offline_evaluation_link.get("deferred_scope"))
    )
    for item in raw_items:
        safe_item = _safe_deferred_scope_item(item)
        if safe_item is None:
            warnings.append("deferred_scope_item_skipped")
            continue
        if safe_item not in combined:
            combined.append(safe_item)

    if len(combined) > MAX_DEFERRED_SCOPE_ITEMS:
        warnings.append("deferred_scope_truncated")
    deduped_warnings = list(dict.fromkeys(warnings))
    return combined[:MAX_DEFERRED_SCOPE_ITEMS], deduped_warnings


def _summary_warnings(
    *,
    online_preview_summary: dict[str, Any],
    offline_preview_summary: dict[str, Any],
    deferred_warnings: list[str],
) -> list[str]:
    warnings = [SUMMARY_WARNING, *deferred_warnings]
    if int(online_preview_summary.get("missing_metric_count") or 0) > 0:
        warnings.append("online_preview_metrics_missing")
    if int(offline_preview_summary.get("missing_metric_count") or 0) > 0:
        warnings.append("offline_preview_metrics_missing")
    if int(offline_preview_summary.get("missing_evaluation_input_count") or 0) > 0:
        warnings.append("offline_preview_inputs_partial")
    return list(dict.fromkeys(warnings))


def build_versioned_evaluation_summary(
    *,
    evaluation_preview: dict[str, Any],
    online_evaluation_link: dict[str, Any],
    offline_evaluation_link: dict[str, Any],
) -> dict[str, Any]:
    online_preview = _online_preview_summary(online_evaluation_link)
    offline_preview = _offline_preview_summary(offline_evaluation_link)
    deferred_scope, deferred_warnings = _combined_deferred_scope(
        evaluation_preview=evaluation_preview,
        online_evaluation_link=online_evaluation_link,
        offline_evaluation_link=offline_evaluation_link,
    )
    return {
        "stage": "admin_versioned_evaluation_summary_v1",
        "summary_version": "v1",
        "schema_version": "admin_versioned_evaluation_summary_schema_v1",
        "summary_type": "preview_only_evaluation_summary",
        "read_only": True,
        "preview_only": True,
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "evaluation_executed": False,
        "scenario_matrix_executed": False,
        "ablation_executed": False,
        "experiment_database_written": False,
        "report_directory_database_created": False,
        "offline_refresh_executed": False,
        "crawler_started": False,
        "scheduler_started": False,
        "automatic_ingestion_performed": False,
        "raw_assets_modified": False,
        "interim_assets_modified": False,
        "processed_assets_modified": False,
        "writes_runtime": False,
        "runtime_records_written": False,
        "writes_processed_assets": False,
        "source_link_summary": _source_link_summary(
            evaluation_preview=evaluation_preview,
            online_evaluation_link=online_evaluation_link,
            offline_evaluation_link=offline_evaluation_link,
        ),
        "online_preview_summary": online_preview,
        "offline_preview_summary": offline_preview,
        "metric_group_summary": _metric_group_summary(online_preview, offline_preview),
        "readiness_summary": _readiness_summary(online_preview, offline_preview),
        "safety_boundary_summary": _safety_boundary_summary(),
        "missing_inputs_summary": _missing_inputs_summary(online_evaluation_link, offline_evaluation_link),
        "deferred_scope": deferred_scope,
        "warnings": _summary_warnings(
            online_preview_summary=online_preview,
            offline_preview_summary=offline_preview,
            deferred_warnings=deferred_warnings,
        ),
    }
