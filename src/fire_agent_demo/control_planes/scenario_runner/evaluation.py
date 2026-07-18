"""Canonical prediction export, Gold isolation scoring, and evaluate_benchmark."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.prediction_export import (
    export_fireagent_prediction_trace,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark
from fire_agent_demo.control_planes.scenario_runner.inputs import safe_dict, safe_list


def export_pipeline_prediction(
    *,
    case_id: str,
    method_id: str,
    pipeline_payload: dict[str, Any],
    runtime_metadata: dict[str, Any],
    run_config: dict[str, Any],
) -> dict[str, Any]:
    return export_fireagent_prediction_trace(
        case_id=case_id,
        system_name=method_id,
        run_config=run_config,
        pipeline_result=pipeline_payload,
        runtime=runtime_metadata,
    )


def evaluate_canonical(
    records: list[dict[str, Any]],
    cases: list[dict[str, Any]],
) -> dict[str, Any]:
    case_ids = [c["case_id"] for c in cases]
    pred_ids = [r["scenario_id"] for r in records]
    if len(set(case_ids)) != len(case_ids):
        raise ValueError("duplicate case IDs")
    if len(set(pred_ids)) != len(pred_ids):
        raise ValueError("duplicate prediction IDs")
    if set(case_ids) != set(pred_ids):
        raise ValueError("case/prediction ID mismatch")
    if any(r.get("status") != "ok" for r in records):
        raise ValueError("failed online runs present")

    predictions = []
    for record in records:
        pred = record.get("canonical_prediction")
        if not isinstance(pred, dict):
            raise ValueError("missing canonical_prediction")
        predictions.append(pred)

    result = evaluate_benchmark(cases, predictions)
    per_case = {
        str(item.get("case_id")): item
        for item in safe_list(result.get("per_case_results"))
        if isinstance(item, dict)
    }
    summary = safe_dict(result.get("metric_summary"))
    for record in records:
        sid = str(record["scenario_id"])
        case_metrics = per_case.get(sid) or {}
        record["evaluation_mode"] = "gold_scored"
        record["evaluation"] = {
            "metric_version": result.get("fireagent_bench_metric_version") or "1.1",
            "case_metrics": {
                "overall_score": case_metrics.get("overall_score"),
                "critical_failure": bool(case_metrics.get("critical_failure")),
            },
            "critical_failure": bool(case_metrics.get("critical_failure")),
            "critical_failure_reasons": safe_list(case_metrics.get("critical_failure_reasons")),
            "benchmark_summary": None,
        }
    return {
        "case_count": result.get("case_count"),
        "raw_safety_gated_overall_score": summary.get("raw_safety_gated_overall_score"),
        "label_aware_safety_gated_score": summary.get("label_aware_safety_gated_score"),
        "critical_failure_rate": summary.get("critical_failure_rate"),
        "strict_output_pass_rate": summary.get("strict_output_pass_rate"),
    }
