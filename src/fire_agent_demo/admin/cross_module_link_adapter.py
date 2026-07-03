from __future__ import annotations

from pathlib import Path
from typing import Any


MAX_SCENARIO_PREVIEW_CHARS = 120
MAX_LINK_SAMPLE_PATHS = 10
MAX_DEFERRED_SCOPE_ITEMS = 20
MAX_LINK_WARNINGS = 20
MAX_LINK_WARNING_CHARS = 200
RUNTIME_AUDIT_LOG_NAME = "admin_audit_log.jsonl"
RUNTIME_INCIDENT_LOG_NAME = "admin_incidents.jsonl"
LINK_WARNING = "This is an admin workflow link only. It does not validate real-world incident facts."
OFFLINE_LINK_WARNING = (
    "This is an admin workflow data browser link only. It summarizes offline dry-run readiness "
    "without executing refresh, ingestion, crawlers, or asset writes."
)
OFFLINE_EVALUATION_LINK_WARNING = (
    "This is an admin workflow evaluation preview link only. It summarizes offline dry-run readiness "
    "without executing benchmark evaluation, offline refresh, ingestion, crawlers, or asset writes."
)
EVALUATION_LINK_WARNING = (
    "This is an admin workflow evaluation preview only. It does not validate real-world incident facts "
    "or execute benchmark evaluation."
)
PREVIEW_METRIC_IDS = (
    "citation_coverage",
    "evidence_bundle_count",
    "matched_rule_count",
    "evidence_result_count",
    "candidate_action_count",
    "blocked_action_count",
    "safety_status",
    "hitl_status",
    "final_response_allowed",
    "dynamic_state_presence",
    "risk_level_present",
    "decision_gate_present",
)
EVALUATION_DEFERRED_SCOPE = (
    "full_benchmark_execution",
    "scenario_matrix_execution",
    "ablation_execution",
    "multi_incident_aggregate_metrics",
    "experiment_database_write",
    "report_directory_database_creation",
    "statistical_comparison_across_runs",
)
OFFLINE_EVALUATION_METRIC_IDS = (
    "source_category_count",
    "source_categories_require_human_review",
    "automatic_ingestion_allowed",
    "asset_path_count",
    "existing_asset_path_count",
    "missing_asset_path_count",
    "processed_asset_path_count",
    "pipeline_stage_count",
    "pipeline_execution_allowed_count",
    "future_write_stage_count",
    "human_review_required_stage_count",
    "review_gate_count",
    "automatic_review_approval_allowed",
    "all_review_gates_not_requested",
    "deferred_scope_count",
)
OFFLINE_EVALUATION_INPUT_GROUPS = (
    "source_categories",
    "asset_readiness_summary",
    "pipeline_stages",
    "review_gates",
    "deferred_scope",
)
OFFLINE_EVALUATION_DEFERRED_SCOPE = (
    "full_benchmark_execution",
    "scenario_matrix_execution",
    "ablation_execution",
    "multi_run_aggregate_evaluation",
    "experiment_database_write",
    "report_directory_database_creation",
    "statistical_comparison_across_runs",
    "offline_refresh_execution",
    "crawler_or_scheduler_start",
    "processed_asset_write",
    "kg_or_graphrag_rebuild",
)
OFFLINE_DRY_RUN_STAGE = "admin_offline_knowledge_dryrun_adapter_v1"


def safe_relative_path(repo_root: Path, path: Path) -> str:
    root = repo_root.resolve()
    resolved = path.resolve()
    try:
        return resolved.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def count_jsonl_records(path: Path) -> int:
    if not path.exists() or not path.is_file():
        return 0

    count = 0
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                count += 1
    return count


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _bounded_preview(text: str, *, max_chars: int = MAX_SCENARIO_PREVIEW_CHARS) -> tuple[str, bool]:
    if max_chars <= 3:
        return "." * max_chars, True
    preview_chars = min(max(len(text) - 1, 0), max_chars - 3)
    if preview_chars <= 0:
        return "...", True
    return f"{text[:preview_chars]}...", True


def _build_session_summary(session: dict[str, Any]) -> dict[str, Any]:
    return {
        "operator_name": session.get("operator_name"),
        "session_id_present": bool(session.get("session_id")),
        "authenticated": bool(session.get("authenticated")),
        "demo_mode": bool(session.get("demo_mode")),
        "research_demo_only": bool(session.get("research_demo_only")),
        "real_world_execution_allowed": False,
    }


def _build_latest_scenario_summary(latest_scenario: str | None) -> dict[str, Any]:
    if not latest_scenario:
        return {"available": False}
    preview, truncated = _bounded_preview(latest_scenario)
    return {
        "available": True,
        "scenario_length": len(latest_scenario),
        "scenario_preview": preview,
        "truncated": truncated,
    }


def _build_latest_context_summary(latest_context: dict[str, Any] | None) -> dict[str, Any]:
    if latest_context is None:
        return {"available": False}

    run_summary = _as_dict(latest_context.get("run_summary"))
    risk_assessment = _as_dict(latest_context.get("risk_assessment"))
    hitl_result = _as_dict(latest_context.get("hitl_result"))
    safety_result = _as_dict(latest_context.get("safety_result"))
    deterministic_final_response = _as_dict(latest_context.get("deterministic_final_response"))
    agent_output = _as_dict(latest_context.get("agent_output"))
    citation_audit = _as_dict(latest_context.get("citation_audit"))

    evidence_bundles = _as_list(latest_context.get("evidence_bundles"))
    evidence_bundle_count = len(evidence_bundles)
    if evidence_bundle_count == 0 and isinstance(run_summary.get("evidence_bundle_count"), int):
        evidence_bundle_count = run_summary["evidence_bundle_count"]

    return {
        "available": True,
        "stage": latest_context.get("stage"),
        "run_status": run_summary.get("status"),
        "risk_level": risk_assessment.get("risk_level"),
        "decision_gate": risk_assessment.get("decision_gate"),
        "hitl_status": hitl_result.get("status") or run_summary.get("hitl_status"),
        "safety_status": safety_result.get("status"),
        "final_status": deterministic_final_response.get("final_status") or run_summary.get("final_status"),
        "final_response_allowed": deterministic_final_response.get("final_response_allowed")
        if "final_response_allowed" in deterministic_final_response
        else run_summary.get("final_response_allowed"),
        "matched_rule_count": len(_as_list(latest_context.get("matched_rules"))),
        "evidence_result_count": len(_as_list(latest_context.get("evidence_results"))),
        "evidence_bundle_count": evidence_bundle_count,
        "candidate_action_count": len(_as_list(agent_output.get("candidate_actions"))),
        "blocked_action_count": len(_as_list(agent_output.get("blocked_actions"))),
        "citation_coverage": citation_audit.get("citation_coverage")
        if "citation_coverage" in citation_audit
        else run_summary.get("citation_coverage"),
        "dynamic_state_present": bool(latest_context.get("dynamic_state_results")),
    }


def _build_latest_record_summary(latest_record: dict[str, Any] | None) -> dict[str, Any]:
    if not latest_record:
        return {"available": False}

    return {
        "available": True,
        "incident_id": latest_record.get("incident_id"),
        "status": latest_record.get("status"),
        "risk_level": latest_record.get("risk_level"),
        "hitl_status": latest_record.get("hitl_status"),
        "final_status": latest_record.get("final_status"),
        "final_response_allowed": latest_record.get("final_response_allowed"),
        "evidence_bundle_count": latest_record.get("evidence_bundle_count"),
        "approval_boundary_present": bool(latest_record.get("approval_boundary")),
        "real_world_execution_allowed": False,
    }


def _build_runtime_reference_summary(repo_root: Path, runtime_dir: Path) -> dict[str, Any]:
    audit_log = runtime_dir / RUNTIME_AUDIT_LOG_NAME
    incident_log = runtime_dir / RUNTIME_INCIDENT_LOG_NAME
    return {
        "runtime_dir": safe_relative_path(repo_root, runtime_dir),
        "audit_log_exists": audit_log.exists(),
        "incident_log_exists": incident_log.exists(),
        "audit_log_record_count": count_jsonl_records(audit_log),
        "incident_log_record_count": count_jsonl_records(incident_log),
    }


def _link_status(
    *,
    latest_scenario: str | None,
    latest_context: dict[str, Any] | None,
    latest_record: dict[str, Any] | None,
) -> str:
    if latest_record is not None:
        return "incident_record_available"
    if latest_context is not None:
        return "context_available"
    if latest_scenario:
        return "scenario_input_available"
    return "no_online_context"


def _metric_available(metric_id: str, value: Any, source: str) -> dict[str, Any]:
    return {
        "metric_id": metric_id,
        "available": True,
        "value": value,
        "source": source,
    }


def _metric_missing(metric_id: str) -> dict[str, Any]:
    return {
        "metric_id": metric_id,
        "available": False,
        "value": None,
        "source": None,
        "reason": "missing_latest_context_field",
    }


def _extract_preview_metrics(latest_context: dict[str, Any] | None) -> tuple[list[dict[str, Any]], list[str]]:
    if latest_context is None:
        return [_metric_missing(metric_id) for metric_id in PREVIEW_METRIC_IDS], list(PREVIEW_METRIC_IDS)

    run_summary = _as_dict(latest_context.get("run_summary"))
    citation_audit = _as_dict(latest_context.get("citation_audit"))
    agent_output = _as_dict(latest_context.get("agent_output"))
    safety_result = _as_dict(latest_context.get("safety_result"))
    hitl_result = _as_dict(latest_context.get("hitl_result"))
    deterministic_final_response = _as_dict(latest_context.get("deterministic_final_response"))
    risk_assessment = _as_dict(latest_context.get("risk_assessment"))

    metrics: list[dict[str, Any]] = []

    if "citation_coverage" in citation_audit:
        metrics.append(
            _metric_available(
                "citation_coverage",
                citation_audit.get("citation_coverage"),
                "latest_context.citation_audit.citation_coverage",
            )
        )
    else:
        metrics.append(_metric_missing("citation_coverage"))

    evidence_bundles = latest_context.get("evidence_bundles")
    if isinstance(evidence_bundles, list):
        metrics.append(
            _metric_available("evidence_bundle_count", len(evidence_bundles), "latest_context.evidence_bundles")
        )
    elif isinstance(run_summary.get("evidence_bundle_count"), int):
        metrics.append(
            _metric_available(
                "evidence_bundle_count",
                run_summary.get("evidence_bundle_count"),
                "latest_context.run_summary.evidence_bundle_count",
            )
        )
    else:
        metrics.append(_metric_missing("evidence_bundle_count"))

    matched_rules = latest_context.get("matched_rules")
    metrics.append(
        _metric_available("matched_rule_count", len(matched_rules), "latest_context.matched_rules")
        if isinstance(matched_rules, list)
        else _metric_missing("matched_rule_count")
    )

    evidence_results = latest_context.get("evidence_results")
    metrics.append(
        _metric_available("evidence_result_count", len(evidence_results), "latest_context.evidence_results")
        if isinstance(evidence_results, list)
        else _metric_missing("evidence_result_count")
    )

    candidate_actions = agent_output.get("candidate_actions")
    metrics.append(
        _metric_available("candidate_action_count", len(candidate_actions), "latest_context.agent_output.candidate_actions")
        if isinstance(candidate_actions, list)
        else _metric_missing("candidate_action_count")
    )

    blocked_actions = agent_output.get("blocked_actions")
    metrics.append(
        _metric_available("blocked_action_count", len(blocked_actions), "latest_context.agent_output.blocked_actions")
        if isinstance(blocked_actions, list)
        else _metric_missing("blocked_action_count")
    )

    if "status" in safety_result:
        metrics.append(_metric_available("safety_status", safety_result.get("status"), "latest_context.safety_result.status"))
    else:
        metrics.append(_metric_missing("safety_status"))

    if "status" in hitl_result:
        metrics.append(_metric_available("hitl_status", hitl_result.get("status"), "latest_context.hitl_result.status"))
    elif "hitl_status" in run_summary:
        metrics.append(_metric_available("hitl_status", run_summary.get("hitl_status"), "latest_context.run_summary.hitl_status"))
    else:
        metrics.append(_metric_missing("hitl_status"))

    if "final_response_allowed" in deterministic_final_response:
        metrics.append(
            _metric_available(
                "final_response_allowed",
                deterministic_final_response.get("final_response_allowed"),
                "latest_context.deterministic_final_response.final_response_allowed",
            )
        )
    elif "final_response_allowed" in run_summary:
        metrics.append(
            _metric_available(
                "final_response_allowed",
                run_summary.get("final_response_allowed"),
                "latest_context.run_summary.final_response_allowed",
            )
        )
    else:
        metrics.append(_metric_missing("final_response_allowed"))

    if "dynamic_state_results" in latest_context:
        metrics.append(
            _metric_available(
                "dynamic_state_presence",
                bool(latest_context.get("dynamic_state_results")),
                "latest_context.dynamic_state_results",
            )
        )
    else:
        metrics.append(_metric_missing("dynamic_state_presence"))

    if "risk_level" in risk_assessment:
        metrics.append(
            _metric_available("risk_level_present", bool(risk_assessment.get("risk_level")), "latest_context.risk_assessment.risk_level")
        )
    else:
        metrics.append(_metric_missing("risk_level_present"))

    if "decision_gate" in risk_assessment:
        metrics.append(
            _metric_available(
                "decision_gate_present",
                bool(risk_assessment.get("decision_gate")),
                "latest_context.risk_assessment.decision_gate",
            )
        )
    else:
        metrics.append(_metric_missing("decision_gate_present"))

    missing_metric_inputs = [metric["metric_id"] for metric in metrics if not metric["available"]]
    return metrics, missing_metric_inputs


def _build_online_metric_preview(latest_context: dict[str, Any] | None) -> tuple[dict[str, Any], list[str]]:
    metrics, missing_metric_inputs = _extract_preview_metrics(latest_context)
    if latest_context is None:
        return {
            "available": False,
            "computed_from_latest_context": False,
            "computed_in_phase_5_2": False,
            "benchmark_executed": False,
            "scenario_matrix_executed": False,
            "ablation_executed": False,
            "metrics": metrics,
        }, missing_metric_inputs

    return {
        "available": True,
        "computed_from_latest_context": True,
        "computed_in_phase_5_2": True,
        "benchmark_executed": False,
        "scenario_matrix_executed": False,
        "ablation_executed": False,
        "metrics": metrics,
    }, missing_metric_inputs


def _metric_binding_status(latest_scenario: str | None, latest_context: dict[str, Any] | None) -> str:
    if latest_context is not None:
        return "preview_metrics_available"
    if latest_scenario:
        return "scenario_only"
    return "not_available"


def _evaluation_readiness(latest_scenario: str | None, latest_context: dict[str, Any] | None) -> dict[str, Any]:
    if latest_context is not None:
        reason = "latest_context_available_for_preview_metrics_only"
        ready_for_preview_metric_binding = True
    elif latest_scenario:
        reason = "scenario_available_but_integrated_context_not_available"
        ready_for_preview_metric_binding = False
    else:
        reason = "latest_context_not_available"
        ready_for_preview_metric_binding = False

    return {
        "ready_for_preview_metric_binding": ready_for_preview_metric_binding,
        "ready_for_full_benchmark": False,
        "ready_for_ablation": False,
        "ready_for_scenario_matrix": False,
        "requires_latest_context": True,
        "requires_human_review_for_full_evaluation": True,
        "reason": reason,
    }


def _offline_link_status(offline_dry_run_summary: Any) -> str:
    if not offline_dry_run_summary:
        return "dry_run_summary_missing"
    if not isinstance(offline_dry_run_summary, dict):
        return "dry_run_summary_invalid"
    if offline_dry_run_summary.get("stage") == OFFLINE_DRY_RUN_STAGE:
        return "dry_run_summary_available"
    return "dry_run_summary_invalid"


def _build_source_category_summary(offline_dry_run_summary: dict[str, Any]) -> dict[str, Any]:
    source_registry = _as_dict(offline_dry_run_summary.get("source_registry_preview"))
    categories = [category for category in _as_list(source_registry.get("source_categories")) if isinstance(category, dict)]
    if not categories:
        return {
            "available": False,
            "category_count": 0,
            "category_ids": [],
            "automatic_ingestion_allowed": False,
            "all_require_human_review": True,
        }

    return {
        "available": True,
        "category_count": len(categories),
        "category_ids": [str(category.get("category_id")) for category in categories if category.get("category_id")],
        "automatic_ingestion_allowed": False,
        "all_require_human_review": all(category.get("human_review_required") is True for category in categories),
    }


def _build_asset_readiness_link_summary(offline_dry_run_summary: dict[str, Any]) -> dict[str, Any]:
    readiness = _as_dict(offline_dry_run_summary.get("asset_readiness_summary"))
    asset_summaries = [summary for summary in readiness.values() if isinstance(summary, dict)]
    existing_paths: list[str] = []
    missing_paths: list[str] = []

    for fallback_path, summary in zip(readiness.keys(), readiness.values()):
        if not isinstance(summary, dict):
            continue
        path = summary.get("path") if isinstance(summary.get("path"), str) else str(fallback_path)
        if summary.get("exists") is True:
            existing_paths.append(path)
        else:
            missing_paths.append(path)

    return {
        "available": bool(asset_summaries),
        "asset_path_count": len(asset_summaries),
        "existing_path_count": len(existing_paths),
        "missing_path_count": len(missing_paths),
        "sample_existing_paths": existing_paths[:MAX_LINK_SAMPLE_PATHS],
        "sample_missing_paths": missing_paths[:MAX_LINK_SAMPLE_PATHS],
        "raw_assets_modified": bool(offline_dry_run_summary.get("raw_assets_modified")),
        "interim_assets_modified": bool(offline_dry_run_summary.get("interim_assets_modified")),
        "processed_assets_modified": bool(offline_dry_run_summary.get("processed_assets_modified")),
    }


def _build_pipeline_stage_link_summary(offline_dry_run_summary: dict[str, Any]) -> dict[str, Any]:
    pipeline_preview = _as_dict(offline_dry_run_summary.get("pipeline_stage_preview"))
    stages = [stage for stage in _as_list(pipeline_preview.get("stages")) if isinstance(stage, dict)]
    write_stage_ids = [
        str(stage.get("stage_id"))
        for stage in stages
        if stage.get("writes_assets") is True and stage.get("stage_id")
    ]
    return {
        "available": bool(stages),
        "pipeline_executed": False,
        "stage_count": len(stages),
        "execution_allowed_in_phase_4_count": sum(
            1 for stage in stages if stage.get("execution_allowed_in_phase_4") is True
        ),
        "write_stage_count": len(write_stage_ids),
        "human_review_required_count": sum(1 for stage in stages if stage.get("human_review_required") is True),
        "write_stage_ids": write_stage_ids,
    }


def _build_review_gate_summary(offline_dry_run_summary: dict[str, Any]) -> dict[str, Any]:
    gates = [gate for gate in _as_list(offline_dry_run_summary.get("review_gates")) if isinstance(gate, dict)]
    return {
        "available": bool(gates),
        "gate_count": len(gates),
        "gate_ids": [str(gate.get("gate_id")) for gate in gates if gate.get("gate_id")],
        "automatic_approval_allowed": False,
        "all_gates_not_requested": all(gate.get("status") == "not_requested" for gate in gates),
    }


def _bounded_deferred_scope(offline_dry_run_summary: dict[str, Any]) -> tuple[list[str], list[str]]:
    deferred_scope = [str(item) for item in _as_list(offline_dry_run_summary.get("deferred_scope"))]
    warnings: list[str] = []
    if len(deferred_scope) > MAX_DEFERRED_SCOPE_ITEMS:
        warnings.append("deferred_scope_truncated")
    return deferred_scope[:MAX_DEFERRED_SCOPE_ITEMS], warnings


def _bounded_warning_text(value: Any) -> str:
    text = str(value)
    if len(text) <= MAX_LINK_WARNING_CHARS:
        return text
    return f"{text[:MAX_LINK_WARNING_CHARS - 3]}..."


def _bounded_source_warnings(offline_dry_run_summary: dict[str, Any]) -> tuple[list[str], list[str]]:
    raw_warnings = _as_list(offline_dry_run_summary.get("warnings"))
    bounded_warnings = [_bounded_warning_text(warning) for warning in raw_warnings[:MAX_LINK_WARNINGS]]
    metadata_warnings: list[str] = []
    if len(raw_warnings) > MAX_LINK_WARNINGS:
        metadata_warnings.append("source_warnings_truncated")
    if any(len(str(warning)) > MAX_LINK_WARNING_CHARS for warning in raw_warnings[:MAX_LINK_WARNINGS]):
        metadata_warnings.append("source_warning_text_truncated")
    return bounded_warnings, metadata_warnings


def _source_warning_summary(offline_dry_run_summary: dict[str, Any]) -> tuple[int, list[str]]:
    raw_warnings = _as_list(offline_dry_run_summary.get("warnings"))
    metadata_warnings: list[str] = []
    if len(raw_warnings) > MAX_LINK_WARNINGS:
        metadata_warnings.append("source_warnings_truncated")
    if any(len(str(warning)) > MAX_LINK_WARNING_CHARS for warning in raw_warnings[:MAX_LINK_WARNINGS]):
        metadata_warnings.append("source_warning_text_truncated")
    return len(raw_warnings), metadata_warnings


def _offline_metric_missing(metric_id: str) -> dict[str, Any]:
    return {
        "metric_id": metric_id,
        "available": False,
        "value": None,
        "source": None,
        "reason": "missing_offline_dry_run_field",
    }


def _offline_evaluation_components(offline_dry_run_summary: dict[str, Any]) -> dict[str, Any]:
    source_registry = _as_dict(offline_dry_run_summary.get("source_registry_preview"))
    raw_categories = source_registry.get("source_categories")
    source_categories_available = isinstance(raw_categories, list)
    source_categories = [category for category in _as_list(raw_categories) if isinstance(category, dict)]

    raw_asset_readiness = offline_dry_run_summary.get("asset_readiness_summary")
    asset_readiness_available = isinstance(raw_asset_readiness, dict)
    asset_readiness = raw_asset_readiness if isinstance(raw_asset_readiness, dict) else {}
    asset_summaries = [summary for summary in asset_readiness.values() if isinstance(summary, dict)]

    pipeline_preview = _as_dict(offline_dry_run_summary.get("pipeline_stage_preview"))
    raw_stages = pipeline_preview.get("stages")
    pipeline_stages_available = isinstance(raw_stages, list)
    pipeline_stages = [stage for stage in _as_list(raw_stages) if isinstance(stage, dict)]

    raw_review_gates = offline_dry_run_summary.get("review_gates")
    review_gates_available = isinstance(raw_review_gates, list)
    review_gates = [gate for gate in _as_list(raw_review_gates) if isinstance(gate, dict)]

    raw_deferred_scope = offline_dry_run_summary.get("deferred_scope")
    deferred_scope_available = isinstance(raw_deferred_scope, list)
    deferred_scope = _as_list(raw_deferred_scope)

    return {
        "source_categories_available": source_categories_available,
        "source_categories": source_categories,
        "asset_readiness_available": asset_readiness_available,
        "asset_readiness": asset_readiness,
        "asset_summaries": asset_summaries,
        "pipeline_stages_available": pipeline_stages_available,
        "pipeline_stages": pipeline_stages,
        "review_gates_available": review_gates_available,
        "review_gates": review_gates,
        "deferred_scope_available": deferred_scope_available,
        "deferred_scope": deferred_scope,
    }


def _missing_offline_evaluation_inputs(offline_dry_run_summary: dict[str, Any]) -> list[str]:
    components = _offline_evaluation_components(offline_dry_run_summary)
    missing: list[str] = []
    if not components["source_categories_available"]:
        missing.append("source_categories")
    if not components["asset_readiness_available"]:
        missing.append("asset_readiness_summary")
    if not components["pipeline_stages_available"]:
        missing.append("pipeline_stages")
    if not components["review_gates_available"]:
        missing.append("review_gates")
    if not components["deferred_scope_available"]:
        missing.append("deferred_scope")
    return missing


def _build_offline_evaluation_input_summary(offline_dry_run_summary: dict[str, Any]) -> dict[str, Any]:
    components = _offline_evaluation_components(offline_dry_run_summary)
    available = not _missing_offline_evaluation_inputs(offline_dry_run_summary)
    return {
        "available": available,
        "source_categories_available": components["source_categories_available"],
        "asset_readiness_available": components["asset_readiness_available"],
        "pipeline_stage_preview_available": components["pipeline_stages_available"],
        "review_gates_available": components["review_gates_available"],
        "deferred_scope_available": components["deferred_scope_available"],
        "source_category_count": len(components["source_categories"]),
        "asset_path_count": len(components["asset_summaries"]),
        "pipeline_stage_count": len(components["pipeline_stages"]),
        "review_gate_count": len(components["review_gates"]),
    }


def _empty_offline_evaluation_input_summary() -> dict[str, Any]:
    return {
        "available": False,
        "source_categories_available": False,
        "asset_readiness_available": False,
        "pipeline_stage_preview_available": False,
        "review_gates_available": False,
        "deferred_scope_available": False,
        "source_category_count": 0,
        "asset_path_count": 0,
        "pipeline_stage_count": 0,
        "review_gate_count": 0,
    }


def _processed_asset_path_count(asset_readiness: dict[str, Any]) -> int:
    count = 0
    for fallback_path, summary in asset_readiness.items():
        summary_path = summary.get("path") if isinstance(summary, dict) else None
        path = str(summary_path if isinstance(summary_path, str) else fallback_path)
        if "data/processed" in path:
            count += 1
    return count


def _extract_offline_evaluation_metrics(offline_dry_run_summary: dict[str, Any] | None) -> tuple[list[dict[str, Any]], list[str]]:
    if not offline_dry_run_summary:
        return [_offline_metric_missing(metric_id) for metric_id in OFFLINE_EVALUATION_METRIC_IDS], list(
            OFFLINE_EVALUATION_METRIC_IDS
        )

    components = _offline_evaluation_components(offline_dry_run_summary)
    metrics: list[dict[str, Any]] = []

    if components["source_categories_available"]:
        source_categories = components["source_categories"]
        metrics.extend(
            [
                _metric_available(
                    "source_category_count",
                    len(source_categories),
                    "offline_dry_run_summary.source_registry_preview.source_categories",
                ),
                _metric_available(
                    "source_categories_require_human_review",
                    all(category.get("human_review_required") is True for category in source_categories),
                    "offline_dry_run_summary.source_registry_preview.source_categories.human_review_required",
                ),
                _metric_available(
                    "automatic_ingestion_allowed",
                    any(category.get("automatic_ingestion_allowed") is True for category in source_categories),
                    "offline_dry_run_summary.source_registry_preview.source_categories.automatic_ingestion_allowed",
                ),
            ]
        )
    else:
        metrics.extend(
            _offline_metric_missing(metric_id)
            for metric_id in (
                "source_category_count",
                "source_categories_require_human_review",
                "automatic_ingestion_allowed",
            )
        )

    if components["asset_readiness_available"]:
        asset_summaries = components["asset_summaries"]
        existing_count = sum(1 for summary in asset_summaries if summary.get("exists") is True)
        metrics.extend(
            [
                _metric_available(
                    "asset_path_count",
                    len(asset_summaries),
                    "offline_dry_run_summary.asset_readiness_summary",
                ),
                _metric_available(
                    "existing_asset_path_count",
                    existing_count,
                    "offline_dry_run_summary.asset_readiness_summary.exists",
                ),
                _metric_available(
                    "missing_asset_path_count",
                    len(asset_summaries) - existing_count,
                    "offline_dry_run_summary.asset_readiness_summary.exists",
                ),
                _metric_available(
                    "processed_asset_path_count",
                    _processed_asset_path_count(components["asset_readiness"]),
                    "offline_dry_run_summary.asset_readiness_summary.path",
                ),
            ]
        )
    else:
        metrics.extend(
            _offline_metric_missing(metric_id)
            for metric_id in (
                "asset_path_count",
                "existing_asset_path_count",
                "missing_asset_path_count",
                "processed_asset_path_count",
            )
        )

    if components["pipeline_stages_available"]:
        pipeline_stages = components["pipeline_stages"]
        metrics.extend(
            [
                _metric_available(
                    "pipeline_stage_count",
                    len(pipeline_stages),
                    "offline_dry_run_summary.pipeline_stage_preview.stages",
                ),
                _metric_available(
                    "pipeline_execution_allowed_count",
                    sum(1 for stage in pipeline_stages if stage.get("execution_allowed_in_phase_4") is True),
                    "offline_dry_run_summary.pipeline_stage_preview.stages.execution_allowed_in_phase_4",
                ),
                _metric_available(
                    "future_write_stage_count",
                    sum(1 for stage in pipeline_stages if stage.get("writes_assets") is True),
                    "offline_dry_run_summary.pipeline_stage_preview.stages.writes_assets",
                ),
                _metric_available(
                    "human_review_required_stage_count",
                    sum(1 for stage in pipeline_stages if stage.get("human_review_required") is True),
                    "offline_dry_run_summary.pipeline_stage_preview.stages.human_review_required",
                ),
            ]
        )
    else:
        metrics.extend(
            _offline_metric_missing(metric_id)
            for metric_id in (
                "pipeline_stage_count",
                "pipeline_execution_allowed_count",
                "future_write_stage_count",
                "human_review_required_stage_count",
            )
        )

    if components["review_gates_available"]:
        review_gates = components["review_gates"]
        metrics.extend(
            [
                _metric_available("review_gate_count", len(review_gates), "offline_dry_run_summary.review_gates"),
                _metric_available(
                    "automatic_review_approval_allowed",
                    any(gate.get("automatic_approval_allowed") is True for gate in review_gates),
                    "offline_dry_run_summary.review_gates.automatic_approval_allowed",
                ),
                _metric_available(
                    "all_review_gates_not_requested",
                    all(gate.get("status") == "not_requested" for gate in review_gates),
                    "offline_dry_run_summary.review_gates.status",
                ),
            ]
        )
    else:
        metrics.extend(
            _offline_metric_missing(metric_id)
            for metric_id in (
                "review_gate_count",
                "automatic_review_approval_allowed",
                "all_review_gates_not_requested",
            )
        )

    if components["deferred_scope_available"]:
        metrics.append(
            _metric_available(
                "deferred_scope_count",
                len(components["deferred_scope"]),
                "offline_dry_run_summary.deferred_scope",
            )
        )
    else:
        metrics.append(_offline_metric_missing("deferred_scope_count"))

    missing_metrics = [metric["metric_id"] for metric in metrics if not metric["available"]]
    return metrics, missing_metrics


def _build_knowledge_asset_metric_preview(
    offline_dry_run_summary: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[str]]:
    metrics, missing_metrics = _extract_offline_evaluation_metrics(offline_dry_run_summary)
    if not offline_dry_run_summary:
        return {
            "available": False,
            "computed_from_offline_dry_run": False,
            "computed_in_phase_5_4": False,
            "benchmark_executed": False,
            "scenario_matrix_executed": False,
            "ablation_executed": False,
            "metrics": metrics,
        }, missing_metrics

    return {
        "available": True,
        "computed_from_offline_dry_run": True,
        "computed_in_phase_5_4": True,
        "benchmark_executed": False,
        "scenario_matrix_executed": False,
        "ablation_executed": False,
        "metrics": metrics,
    }, missing_metrics


def _offline_evaluation_binding_status(link_status: str, missing_inputs: list[str]) -> str:
    if link_status != "dry_run_summary_available":
        return "not_available"
    if missing_inputs:
        return "preview_inputs_partial"
    return "preview_inputs_available"


def _offline_evaluation_readiness(link_status: str, missing_inputs: list[str]) -> dict[str, Any]:
    if link_status != "dry_run_summary_available":
        ready_for_preview = False
        reason = "offline_dry_run_summary_not_available"
    elif missing_inputs:
        ready_for_preview = True
        reason = "offline_dry_run_available_but_some_preview_inputs_missing"
    else:
        ready_for_preview = True
        reason = "offline_dry_run_available_for_preview_metrics_only"

    return {
        "ready_for_preview_metric_binding": ready_for_preview,
        "ready_for_full_benchmark": False,
        "ready_for_ablation": False,
        "ready_for_scenario_matrix": False,
        "requires_online_context_for_incident_metrics": True,
        "requires_human_review_for_full_evaluation": True,
        "requires_explicit_approval_for_asset_writes": True,
        "reason": reason,
    }


def _combined_offline_evaluation_deferred_scope(
    offline_dry_run_summary: dict[str, Any],
) -> tuple[list[str], list[str]]:
    combined: list[str] = []
    for item in list(OFFLINE_EVALUATION_DEFERRED_SCOPE) + _as_list(offline_dry_run_summary.get("deferred_scope")):
        text = str(item)
        if text not in combined:
            combined.append(text)

    warnings: list[str] = []
    if len(combined) > MAX_DEFERRED_SCOPE_ITEMS:
        warnings.append("deferred_scope_truncated")
    return combined[:MAX_DEFERRED_SCOPE_ITEMS], warnings


def build_online_data_browser_link(
    *,
    repo_root: Path,
    runtime_dir: Path,
    session: dict[str, Any],
    latest_scenario: str | None,
    latest_context: dict[str, Any] | None,
    latest_record: dict[str, Any] | None,
) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    runtime_dir = runtime_dir.resolve()
    return {
        "stage": "admin_online_data_browser_link_v1",
        "link_type": "online_incident_flow_to_data_browser",
        "read_only": True,
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
        "raw_assets_modified": False,
        "interim_assets_modified": False,
        "runtime_records_modified": False,
        "link_status": _link_status(
            latest_scenario=latest_scenario,
            latest_context=latest_context,
            latest_record=latest_record,
        ),
        "session_summary": _build_session_summary(session),
        "latest_scenario_summary": _build_latest_scenario_summary(latest_scenario),
        "latest_context_summary": _build_latest_context_summary(latest_context),
        "latest_record_summary": _build_latest_record_summary(latest_record),
        "runtime_reference_summary": _build_runtime_reference_summary(repo_root, runtime_dir),
        "warnings": [LINK_WARNING],
    }


def build_offline_data_browser_link(
    *,
    offline_dry_run_summary: dict[str, Any] | None,
) -> dict[str, Any]:
    link_status = _offline_link_status(offline_dry_run_summary)
    summary = (
        offline_dry_run_summary
        if link_status == "dry_run_summary_available" and isinstance(offline_dry_run_summary, dict)
        else {}
    )
    deferred_scope, deferred_warnings = _bounded_deferred_scope(summary)
    source_warnings, source_warning_metadata = _bounded_source_warnings(summary)
    warnings = [OFFLINE_LINK_WARNING, *deferred_warnings, *source_warning_metadata, *source_warnings]

    if link_status == "dry_run_summary_invalid":
        warnings.append("offline_dry_run_summary_invalid")
    elif link_status == "dry_run_summary_missing":
        warnings.append("offline_dry_run_summary_missing")

    return {
        "stage": "admin_offline_data_browser_link_v1",
        "link_type": "offline_knowledge_flow_to_data_browser",
        "read_only": True,
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
        "raw_assets_modified": False,
        "interim_assets_modified": False,
        "writes_runtime": False,
        "runtime_records_written": False,
        "writes_processed_assets": False,
        "offline_refresh_executed": False,
        "crawler_started": False,
        "scheduler_started": False,
        "external_network_called": False,
        "link_status": link_status,
        "source_category_summary": _build_source_category_summary(summary),
        "asset_readiness_link_summary": _build_asset_readiness_link_summary(summary),
        "pipeline_stage_link_summary": _build_pipeline_stage_link_summary(summary),
        "review_gate_summary": _build_review_gate_summary(summary),
        "deferred_scope": deferred_scope,
        "warnings": warnings,
    }


def build_offline_evaluation_link(
    *,
    offline_dry_run_summary: dict[str, Any] | None,
) -> dict[str, Any]:
    link_status = _offline_link_status(offline_dry_run_summary)
    summary = (
        offline_dry_run_summary
        if link_status == "dry_run_summary_available" and isinstance(offline_dry_run_summary, dict)
        else {}
    )
    missing_inputs = (
        _missing_offline_evaluation_inputs(summary)
        if link_status == "dry_run_summary_available"
        else list(OFFLINE_EVALUATION_INPUT_GROUPS)
    )
    metric_preview, missing_metrics = _build_knowledge_asset_metric_preview(
        summary if link_status == "dry_run_summary_available" else None
    )
    deferred_scope, deferred_warnings = _combined_offline_evaluation_deferred_scope(summary)
    source_warning_count, source_warning_metadata = _source_warning_summary(summary)
    warnings = [
        OFFLINE_EVALUATION_LINK_WARNING,
        *deferred_warnings,
        *source_warning_metadata,
    ]

    if link_status == "dry_run_summary_invalid":
        warnings.append("offline_dry_run_summary_invalid")
    elif link_status == "dry_run_summary_missing":
        warnings.append("offline_dry_run_summary_missing")

    return {
        "stage": "admin_offline_evaluation_link_v1",
        "link_type": "offline_knowledge_flow_to_evaluation_preview",
        "read_only": True,
        "preview_only": True,
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
        "raw_assets_modified": False,
        "interim_assets_modified": False,
        "writes_runtime": False,
        "runtime_records_written": False,
        "writes_processed_assets": False,
        "offline_refresh_executed": False,
        "crawler_started": False,
        "scheduler_started": False,
        "external_network_called": False,
        "evaluation_executed": False,
        "scenario_matrix_executed": False,
        "ablation_executed": False,
        "experiment_database_written": False,
        "report_directory_database_created": False,
        "link_status": link_status,
        "evaluation_binding_status": _offline_evaluation_binding_status(link_status, missing_inputs),
        "offline_evaluation_input_summary": _build_offline_evaluation_input_summary(summary)
        if link_status == "dry_run_summary_available"
        else _empty_offline_evaluation_input_summary(),
        "knowledge_asset_metric_preview": metric_preview,
        "evaluation_readiness": _offline_evaluation_readiness(link_status, missing_inputs),
        "missing_evaluation_inputs": missing_inputs,
        "missing_metric_inputs": missing_metrics,
        "warning_count": source_warning_count,
        "source_warning_count": source_warning_count,
        "deferred_scope": deferred_scope,
        "warnings": warnings,
    }


def build_online_evaluation_link(
    *,
    latest_scenario: str | None,
    latest_context: dict[str, Any] | None,
    latest_record: dict[str, Any] | None,
) -> dict[str, Any]:
    online_metric_preview, missing_metric_inputs = _build_online_metric_preview(latest_context)
    return {
        "stage": "admin_online_evaluation_link_v1",
        "link_type": "online_incident_flow_to_evaluation_preview",
        "read_only": True,
        "preview_only": True,
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
        "writes_runtime": False,
        "runtime_records_written": False,
        "writes_processed_assets": False,
        "evaluation_executed": False,
        "scenario_matrix_executed": False,
        "ablation_executed": False,
        "experiment_database_written": False,
        "report_directory_database_created": False,
        "link_status": _link_status(
            latest_scenario=latest_scenario,
            latest_context=latest_context,
            latest_record=latest_record,
        ),
        "metric_binding_status": _metric_binding_status(latest_scenario, latest_context),
        "scenario_summary": _build_latest_scenario_summary(latest_scenario),
        "online_metric_preview": online_metric_preview,
        "evaluation_readiness": _evaluation_readiness(latest_scenario, latest_context),
        "latest_record_summary": _build_latest_record_summary(latest_record),
        "missing_metric_inputs": missing_metric_inputs,
        "deferred_scope": list(EVALUATION_DEFERRED_SCOPE),
        "warnings": [EVALUATION_LINK_WARNING],
    }
