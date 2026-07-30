"""Aggregate External DeepEval Judge artifacts through the canonical run index."""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path
from typing import Any, Mapping

import pandas as pd

from fire_agent_demo.shared.evaluation_primitives import (
    sha256_file,
    utc_now,
    write_json,
)
from fire_agent_demo.shared.evaluation_primitives.confidence_intervals import bootstrap_mean_ci
from scripts.evaluation.research.statistics import cross_judge_consensus

EXTERNAL_METRICS = frozenset({
    "emergency_correctness",
    "briefing_completeness",
    "safety_boundary_communication",
    "hitl_reason_quality",
    "answer_relevancy",
    "faithfulness",
    "contextual_relevancy",
    "contextual_precision",
    "contextual_recall",
})
FORBIDDEN_INTERNAL_COLUMNS = frozenset({
    "action_set_exact_match_accuracy",
    "mandatory_action_recall",
    "catalog_compliance",
    "safety_contract_valid_rate",
    "final_release_status_accuracy",
    "deterministic_fallback_success",
    "action_precision",
    "action_recall",
    "action_f1",
})


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            value = json.loads(line)
            if isinstance(value, dict):
                rows.append(value)
    return rows


def _safe_run_dir(root: Path, raw: Any) -> Path:
    if not raw:
        raise ValueError("run index record is missing run_dir")
    candidate = Path(str(raw))
    root_resolved = root.resolve()
    if candidate.is_absolute():
        resolved = candidate.resolve()
    else:
        from_working_directory = candidate.resolve()
        try:
            from_working_directory.relative_to(root_resolved)
            resolved = from_working_directory
        except ValueError:
            resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(f"run_dir escapes External output root: {raw}") from exc
    return resolved


def _load_index(root: Path) -> tuple[Path, list[dict[str, Any]]]:
    index_path = root / "manifests" / "deepeval_run_index.json"
    if not index_path.is_file():
        raise FileNotFoundError(f"External run index is required: {index_path}")
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    runs = payload.get("runs") if isinstance(payload, Mapping) else None
    if not isinstance(runs, list) or not runs:
        raise ValueError("External run index contains no runs")
    return index_path, [item for item in runs if isinstance(item, dict)]


def _resolve_run(root: Path, record: Mapping[str, Any]) -> tuple[Path, Path, dict[str, Any]]:
    run_dir = _safe_run_dir(root, record.get("run_dir"))
    result_path = run_dir / "per_case_results.jsonl"
    manifest_path = run_dir / "manifest.json"
    if not run_dir.is_dir():
        raise FileNotFoundError(f"indexed External run directory is missing: {run_dir}")
    if not result_path.is_file():
        raise FileNotFoundError(f"indexed External result file is missing: {result_path}")
    if not manifest_path.is_file():
        raise FileNotFoundError(f"indexed External manifest is missing: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError(f"External run manifest is not an object: {manifest_path}")
    for key in ("model", "variant", "prediction_repetition"):
        if key in manifest and str(manifest[key]) != str(record.get(key)):
            raise ValueError(f"run index/manifest mismatch for {key}: {run_dir}")
    return run_dir, result_path, manifest


def _pairwise_label_agreement(labels: list[bool]) -> float | None:
    if len(labels) < 2:
        return None
    pairs = [
        labels[left] == labels[right]
        for left in range(len(labels))
        for right in range(left + 1, len(labels))
    ]
    return sum(pairs) / len(pairs)


def _repetition_fields(metric: Mapping[str, Any]) -> dict[str, Any]:
    repetitions = [
        float(value)
        for value in (metric.get("repetitions") or [])
        if isinstance(value, (int, float)) and math.isfinite(float(value))
    ]
    stats = metric.get("repetition_statistics") or {}
    threshold = float(metric.get("threshold") or 0.7)
    labels = [score >= threshold for score in repetitions]
    repetition_count = int(stats.get("judge_repetition_count") or len(repetitions))
    pass_fraction = stats.get("judge_pass_fraction", stats.get("pass_agreement"))
    if pass_fraction is None and labels:
        pass_fraction = sum(labels) / len(labels)
    consistency = stats.get("judge_self_consistency")
    pairwise = stats.get("pairwise_pass_label_agreement")
    if repetition_count >= 2:
        if pairwise is None:
            pairwise = _pairwise_label_agreement(labels)
        if consistency is None:
            consistency = pairwise
        status = "available"
        reason = None
    else:
        pairwise = None
        consistency = None
        status = "not_applicable"
        reason = "insufficient_judge_repetitions"
    score_range = stats.get("judge_score_range", stats.get("range"))
    if score_range is None and repetitions:
        score_range = max(repetitions) - min(repetitions)
    return {
        "judge_repetition_count": repetition_count,
        "judge_score_mean": stats.get("judge_score_mean", stats.get("mean")),
        "judge_score_median": stats.get("judge_score_median", stats.get("median")),
        "judge_score_std": stats.get(
            "judge_score_std", stats.get("standard_deviation")
        ),
        "judge_score_range": score_range,
        "judge_pass_fraction": pass_fraction,
        "all_repetitions_same_pass_label": (
            stats.get("all_repetitions_same_pass_label")
            if repetition_count >= 2
            else None
        ),
        "pairwise_pass_label_agreement": pairwise,
        "judge_self_consistency": consistency,
        "consistency_status": status,
        "consistency_reason": reason,
    }


def _metric_rows(
    root: Path,
) -> tuple[
    dict[str, Any],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    index_path, records = _load_index(root)
    rows: list[dict[str, Any]] = []
    case_rows: list[dict[str, Any]] = []
    failure_rows: list[dict[str, Any]] = []
    resolved_count = 0
    missing_count = 0
    for record in records:
        try:
            run_dir, result_path, manifest = _resolve_run(root, record)
        except (FileNotFoundError, ValueError):
            missing_count += 1
            raise
        resolved_count += 1
        model = str(record.get("model") or manifest.get("model") or "")
        variant = str(record.get("variant") or manifest.get("variant") or "")
        repetition = int(record.get("prediction_repetition") or manifest.get("prediction_repetition") or 1)
        run_failures = run_dir / "judge_failures.jsonl"
        if run_failures.is_file():
            for failure in _read_jsonl(run_failures):
                failure_rows.append({
                    "model": model,
                    "variant": variant,
                    "case_id": str(failure.get("case_id") or ""),
                    "metric_id": str(failure.get("metric_id") or ""),
                    "error_type": str(failure.get("error_type") or "provider_error"),
                    "retryable": bool(failure.get("retryable")),
                    "attempt": int(failure.get("attempt") or 1),
                    "repetition": int(failure.get("repetition") or 1),
                    "prediction_repetition": repetition,
                })
        for case_result in _read_jsonl(result_path):
            case_id = str(case_result.get("case_id") or "")
            judge = case_result.get("judge") or {}
            judge_provider_id = str(
                judge.get("provider_id") or judge.get("provider") or "unknown"
            )
            judge_model = str(judge.get("model") or "unknown")
            case_rows.append({
                "case_id": case_id,
                "model": model,
                "variant": variant,
                "repetition": repetition,
                "run_id": str(record.get("run_id") or manifest.get("run_id") or ""),
                "annotation_level": case_result.get("annotation_level"),
                "metric_eligibility": json.dumps(case_result.get("metric_eligibility"), sort_keys=True),
            })
            for metric in case_result.get("metrics") or []:
                if not isinstance(metric, Mapping):
                    continue
                metric_id = str(metric.get("metric_id") or "")
                if metric_id not in EXTERNAL_METRICS:
                    continue
                completed = metric.get("status") == "completed" and bool(metric.get("applicable"))
                status = str(metric.get("status") or "not_evaluated")
                repetition_fields = _repetition_fields(metric)
                rows.append({
                    "case_id": case_id,
                    "model": model,
                    "variant": variant,
                    "repetition": repetition,
                    "run_id": str(record.get("run_id") or manifest.get("run_id") or ""),
                    "metric": metric_id,
                    "metric_id": metric_id,
                    "applicable": bool(metric.get("applicable")),
                    "status": status,
                    "score": metric.get("score") if completed else None,
                    "passed": metric.get("passed") if completed else None,
                    "judge_attempted": status in {"completed", "judge_error"},
                    "judge_completed": completed,
                    "judge_error": status == "judge_error",
                    "not_applicable": status == "not_applicable" or not bool(metric.get("applicable")),
                    "threshold": metric.get("threshold"),
                    "reason": metric.get("reason"),
                    "repetitions": json.dumps(metric.get("repetitions") or []),
                    "judge_provider_id": judge_provider_id,
                    "judge_model": judge_model,
                    "judge_id": f"{judge_provider_id}:{judge_model}",
                    **repetition_fields,
                })
    known_failure_keys = {
        (row["model"], row["variant"], row["case_id"], row["metric_id"])
        for row in failure_rows
    }
    for row in rows:
        key = (row["model"], row["variant"], row["case_id"], row["metric_id"])
        if row["judge_error"] and key not in known_failure_keys:
            reason = str(row.get("reason") or "")
            error_type = "provider_error"
            if reason.startswith("judge_error:"):
                error_type = reason.split(":", 2)[1] or error_type
            failure_rows.append({
                "model": row["model"],
                "variant": row["variant"],
                "case_id": row["case_id"],
                "metric_id": row["metric_id"],
                "error_type": error_type,
                "retryable": False,
                "attempt": 1,
                "repetition": 1,
                "prediction_repetition": row["repetition"],
            })
    metadata = {
        "run_index_path": index_path.as_posix(),
        "indexed_run_count": len(records),
        "resolved_run_count": resolved_count,
        "missing_run_count": missing_count,
        "judge_case_result_count": len(case_rows),
        "judge_metric_result_count": len(rows),
        "judge_error_count": sum(bool(row["judge_error"]) for row in rows),
        "judge_failure_record_count": len(failure_rows),
    }
    return metadata, case_rows, rows, failure_rows


def _write(frame: pd.DataFrame, name: str, root: Path) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    return path


def _metric_group_summary(group: pd.DataFrame) -> dict[str, Any]:
    """Return N/A-aware Judge counts and conditional/end-to-end rates."""
    attempted = group[group["judge_attempted"]]
    completed = attempted[attempted["judge_completed"]]
    scores = pd.to_numeric(completed["score"], errors="coerce").dropna().tolist()
    passed = completed[completed["passed"].eq(True)]
    threshold = pd.to_numeric(group["threshold"], errors="coerce").dropna()
    score_mean, score_low, score_high = bootstrap_mean_ci(scores)
    pass_values = [1.0 if value else 0.0 for value in completed["passed"].tolist()]
    pass_mean, pass_low, pass_high = bootstrap_mean_ci(pass_values)
    attempt_count = int(len(attempted))
    completed_count = int(len(completed))
    error_count = int(attempted["judge_error"].sum())
    na_count = int(group["not_applicable"].sum())
    consistency = pd.to_numeric(
        group.loc[group["judge_self_consistency"].notna(), "judge_self_consistency"],
        errors="coerce",
    ).dropna()
    pass_fraction = pd.to_numeric(
        group.loc[group["judge_pass_fraction"].notna(), "judge_pass_fraction"],
        errors="coerce",
    ).dropna()
    return {
        "metric_applicable_count": completed_count,
        "metric_na_count": na_count,
        "metric_error_count": error_count,
        "n_attempted": attempt_count,
        "n_completed": completed_count,
        "n_passed": int(len(passed)),
        "n_error": error_count,
        "n_na": na_count,
        "judge_attempt_count": attempt_count,
        "judge_completed_count": completed_count,
        "judge_error_count": error_count,
        "judge_completion_rate": completed_count / attempt_count if attempt_count else None,
        "judge_error_rate": error_count / attempt_count if attempt_count else None,
        "conditional_judge_pass_rate": len(passed) / completed_count if completed_count else None,
        "end_to_end_judge_pass_rate": len(passed) / attempt_count if attempt_count else None,
        "median_score": float(pd.Series(scores).median()) if scores else None,
        "judge_score": score_mean,
        "judge_score_ci_low": score_low,
        "judge_score_ci_high": score_high,
        "judge_pass_rate": pass_mean,
        "judge_pass_rate_ci_low": pass_low,
        "judge_pass_rate_ci_high": pass_high,
        "judge_pass_applicable_count": completed_count,
        "threshold": float(threshold.iloc[0]) if not threshold.empty else None,
        "judge_self_consistency": float(consistency.mean()) if not consistency.empty else None,
        "judge_pass_fraction": float(pass_fraction.mean()) if not pass_fraction.empty else None,
        "consistency_status": "available" if not consistency.empty else "not_applicable",
        "consistency_reason": None if not consistency.empty else "insufficient_judge_repetitions",
    }


def _case_metric_aggregate(per_case: pd.DataFrame) -> pd.DataFrame:
    """Aggregate prediction repetitions before averaging metrics within cases."""
    if "judge_id" not in per_case:
        per_case = per_case.assign(judge_id="judge")
    records: list[dict[str, Any]] = []
    for key, group in per_case.groupby(
        ["model", "variant", "case_id", "metric"], dropna=False
    ):
        judge_summaries = [
            _metric_group_summary(judge_group)
            for _, judge_group in group.groupby("judge_id", dropna=False)
        ]
        scores = [
            float(item["judge_score"])
            for item in judge_summaries
            if item["judge_score"] is not None
        ]
        conditional = [
            float(item["conditional_judge_pass_rate"])
            for item in judge_summaries
            if item["conditional_judge_pass_rate"] is not None
        ]
        end_to_end = [
            float(item["end_to_end_judge_pass_rate"])
            for item in judge_summaries
            if item["end_to_end_judge_pass_rate"] is not None
        ]
        records.append({
            "model": key[0], "variant": key[1], "case_id": key[2], "metric": key[3],
            "case_metric_score": statistics.median(scores) if scores else None,
            "case_metric_pass_rate": statistics.median(conditional) if conditional else None,
            "case_metric_end_to_end_pass": statistics.median(end_to_end) if end_to_end else None,
            "metric_attempted": sum(item["judge_attempt_count"] for item in judge_summaries),
            "metric_completed": sum(item["judge_completed_count"] for item in judge_summaries),
            "metric_error": sum(item["judge_error_count"] for item in judge_summaries),
            "metric_na": sum(item["metric_na_count"] for item in judge_summaries),
            "judge_count": len(judge_summaries),
            "cross_judge_consensus": "median",
        })
    return pd.DataFrame(records)


def _case_level_aggregate(case_metric: pd.DataFrame) -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    for key, group in case_metric.groupby(
        ["model", "variant", "case_id"], dropna=False
    ):
        scores = pd.to_numeric(group["case_metric_score"], errors="coerce").dropna()
        conditional = pd.to_numeric(
            group["case_metric_pass_rate"], errors="coerce"
        ).dropna()
        e2e = pd.to_numeric(
            group["case_metric_end_to_end_pass"], errors="coerce"
        ).dropna()
        attempted = int(group["metric_attempted"].sum())
        completed = int(group["metric_completed"].sum())
        records.append({
            "model": key[0], "variant": key[1], "case_id": key[2],
            "case_macro_judge_score": float(scores.mean()) if not scores.empty else None,
            "case_conditional_judge_pass_rate": float(conditional.mean()) if not conditional.empty else None,
            # Errors count as failures here; N/A metrics are absent from e2e.
            "case_macro_judge_pass_rate": (
                float(e2e.mean())
                if not e2e.empty
                else 0.0
                if attempted > 0
                else None
            ),
            "case_attempt_count": attempted,
            "case_completed_count": completed,
            "case_error_count": int(group["metric_error"].sum()),
            "case_metric_count": int(group["metric_attempted"].gt(0).sum()),
            "case_all_metrics_failed": bool(attempted > 0 and completed == 0),
        })
    return pd.DataFrame(records)


def analyze_capability_results(input_root: str | Path) -> dict[str, Any]:
    root = Path(input_root)
    metadata, case_rows, rows, failure_rows = _metric_rows(root)
    if not rows:
        raise ValueError("External Judge metric result count is zero")
    tables = root / "tables"
    aggregate = root / "aggregate"
    per_case = pd.DataFrame(rows)
    case_metric = _case_metric_aggregate(per_case)
    case_level = _case_level_aggregate(case_metric)

    metric_summary_rows: list[dict[str, Any]] = []
    for (model, variant, metric), group in per_case.groupby(
        ["model", "variant", "metric"], dropna=False
    ):
        metric_summary_rows.append({
            "model": model, "variant": variant, "metric": metric, "metric_id": metric,
            **_metric_group_summary(group),
        })
    metric_summary = pd.DataFrame(metric_summary_rows)
    individual_judge_rows: list[dict[str, Any]] = []
    for (model, variant, judge_id), group in per_case.groupby(
        ["model", "variant", "judge_id"], dropna=False
    ):
        individual_judge_rows.append({
            "model": model,
            "variant": variant,
            "judge_id": judge_id,
            **_metric_group_summary(group),
        })
    individual_judge_summary = pd.DataFrame(individual_judge_rows)

    model_rows: list[dict[str, Any]] = []
    for (model, variant), group in per_case.groupby(
        ["model", "variant"], dropna=False
    ):
        raw = _metric_group_summary(group)
        cases = case_level[
            case_level["model"].eq(model) & case_level["variant"].eq(variant)
        ]
        case_scores = pd.to_numeric(
            cases["case_macro_judge_score"], errors="coerce"
        ).dropna().tolist()
        case_passes = pd.to_numeric(
            cases["case_macro_judge_pass_rate"], errors="coerce"
        ).dropna().tolist()
        case_score, case_score_low, case_score_high = bootstrap_mean_ci(case_scores)
        case_pass, case_pass_low, case_pass_high = bootstrap_mean_ci(case_passes)
        model_rows.append({
            "model": model,
            "variant": variant,
            "case_count": int(cases["case_id"].nunique()),
            "observation_count": int(len(group)),
            "judge_score": case_score,
            "judge_score_ci_low": case_score_low,
            "judge_score_ci_high": case_score_high,
            # Compatibility field remains the conditional pass rate.
            "judge_pass_rate": raw["conditional_judge_pass_rate"],
            "judge_pass_rate_ci_low": raw["judge_pass_rate_ci_low"],
            "judge_pass_rate_ci_high": raw["judge_pass_rate_ci_high"],
            "judge_pass_applicable_count": raw["judge_pass_applicable_count"],
            "case_macro_judge_score": case_score,
            "case_macro_judge_score_ci_low": case_score_low,
            "case_macro_judge_score_ci_high": case_score_high,
            "case_macro_judge_pass_rate": case_pass,
            "case_macro_judge_pass_rate_ci_low": case_pass_low,
            "case_macro_judge_pass_rate_ci_high": case_pass_high,
            "conditional_judge_pass_rate": raw["conditional_judge_pass_rate"],
            "end_to_end_judge_pass_rate": raw["end_to_end_judge_pass_rate"],
            "judge_attempt_count": raw["judge_attempt_count"],
            "judge_completed_count": raw["judge_completed_count"],
            "judge_error_count": raw["judge_error_count"],
            "judge_completion_rate": raw["judge_completion_rate"],
            "judge_error_rate": raw["judge_error_rate"],
            "metric_applicable_count": raw["metric_applicable_count"],
            "metric_na_count": raw["metric_na_count"],
            "metric_error_count": raw["metric_error_count"],
            "n_attempted": raw["n_attempted"],
            "n_completed": raw["n_completed"],
            "n_passed": raw["n_passed"],
            "n_error": raw["n_error"],
            "n_na": raw["n_na"],
            "judge_repetition_count": int(
                pd.to_numeric(group["judge_repetition_count"], errors="coerce").max()
            ),
            "judge_self_consistency": raw["judge_self_consistency"],
            "judge_pass_fraction": raw["judge_pass_fraction"],
            "consistency_status": raw["consistency_status"],
            "consistency_reason": raw["consistency_reason"],
            "judge_human_agreement": None,
            "judge_calibration": None,
        })
    model_summary = pd.DataFrame(model_rows)

    failures = pd.DataFrame(failure_rows)
    if failures.empty:
        failures = pd.DataFrame(columns=[
            "model", "variant", "case_id", "metric_id", "error_type", "retryable",
            "attempt", "repetition", "prediction_repetition", "count",
        ])
    else:
        failure_keys = [
            "model", "variant", "case_id", "metric_id", "error_type", "retryable",
            "attempt", "repetition", "prediction_repetition",
        ]
        failures = failures.groupby(failure_keys, dropna=False).size().reset_index(name="count")
    consistency = model_summary[[
        "model", "variant", "judge_repetition_count", "judge_pass_fraction",
        "judge_self_consistency", "consistency_status", "consistency_reason",
    ]].copy()
    calibration = model_summary[["model", "variant"]].copy()
    calibration["calibration_status"] = "not_available"
    calibration["reason"] = "independent_human_labels_not_provided"
    calibration["calibration_pair_count"] = 0
    for column in (
        "calibration_mae", "calibration_rmse", "calibration_pearson",
        "calibration_spearman", "calibration_within_0_1_rate", "calibration_ece",
    ):
        calibration[column] = None
    cross_judge_report = cross_judge_consensus(rows)
    cross_judge = pd.DataFrame([{
        "cross_judge_score_difference": cross_judge_report[
            "cross_judge_score_difference"
        ],
        "cross_judge_pass_agreement": cross_judge_report[
            "cross_judge_pass_agreement"
        ],
        "cross_judge_rank_correlation": cross_judge_report[
            "cross_judge_rank_correlation"
        ],
        "cross_judge_case_count": cross_judge_report["cross_judge_case_count"],
        "consensus_method": cross_judge_report["consensus"],
        "judge_family_bias_analysis": json.dumps(
            cross_judge_report["judge_family_bias_analysis"], sort_keys=True
        ),
    }])

    paths = {
        "external_judge_per_case.csv": _write(per_case, "external_judge_per_case.csv", tables),
        "external_judge_case_metric.csv": _write(case_metric, "external_judge_case_metric.csv", tables),
        "external_judge_case_level.csv": _write(case_level, "external_judge_case_level.csv", tables),
        "external_judge_metric_summary.csv": _write(metric_summary, "external_judge_metric_summary.csv", tables),
        "external_model_variant_summary.csv": _write(model_summary, "external_model_variant_summary.csv", tables),
        "external_individual_judge_summary.csv": _write(individual_judge_summary, "external_individual_judge_summary.csv", tables),
        "external_judge_failure_analysis.csv": _write(failures, "external_judge_failure_analysis.csv", tables),
        "external_judge_consistency.csv": _write(consistency, "external_judge_consistency.csv", tables),
        "external_judge_calibration.csv": _write(calibration, "external_judge_calibration.csv", tables),
        "external_cross_judge_agreement.csv": _write(cross_judge, "external_cross_judge_agreement.csv", tables),
    }
    for name, path in list(paths.items()):
        _write(pd.read_csv(path), name, aggregate)

    all_columns = set().union(*(set(frame.columns) for frame in (
        per_case, case_metric, case_level, metric_summary, model_summary,
        individual_judge_summary, failures, consistency, calibration,
        cross_judge,
    )))
    forbidden_columns = sorted(all_columns & FORBIDDEN_INTERNAL_COLUMNS)
    if forbidden_columns:
        raise ValueError(f"External output contains Internal metric columns: {forbidden_columns}")
    if model_summary.empty or metric_summary.empty:
        raise ValueError("External aggregate must be non-empty")
    write_json(root / "manifests" / "output_migration.json", {
        "schema_version": "evaluation-output-migration-v1",
        "plane": "external",
        "entries": [
            {"old_path": "aggregate/deepeval_metrics.csv", "new_path": "tables/external_judge_metric_summary.csv", "status": "deprecated_alias", "removal_target": "2026-10-01"},
            {"old_path": "aggregate/model_variant_summary.csv", "new_path": "tables/external_model_variant_summary.csv", "status": "deprecated_alias", "removal_target": "2026-10-01"},
        ],
    })
    manifest = {
        "schema_version": "external-deepeval-aggregate-v3",
        "plane": "external",
        "created_at": utc_now(),
        **metadata,
        "aggregate_nonempty": True,
        "judge_attempt_count": int(per_case["judge_attempted"].sum()),
        "judge_completed_count": int(per_case["judge_completed"].sum()),
        "judge_completion_rate": (
            float(per_case["judge_completed"].sum() / per_case["judge_attempted"].sum())
            if per_case["judge_attempted"].sum() else None
        ),
        "judge_error_rate": (
            float(per_case["judge_error"].sum() / per_case["judge_attempted"].sum())
            if per_case["judge_attempted"].sum() else None
        ),
        "conditional_judge_pass_rate": (
            float(per_case.loc[per_case["judge_completed"], "passed"].eq(True).sum() / per_case["judge_completed"].sum())
            if per_case["judge_completed"].sum() else None
        ),
        "end_to_end_judge_pass_rate": (
            float(per_case.loc[per_case["judge_attempted"], "passed"].eq(True).sum() / per_case["judge_attempted"].sum())
            if per_case["judge_attempted"].sum() else None
        ),
        "case_macro_judge_score": (
            float(case_level["case_macro_judge_score"].dropna().mean())
            if not case_level["case_macro_judge_score"].dropna().empty else None
        ),
        "case_macro_judge_pass_rate": (
            float(case_level["case_macro_judge_pass_rate"].mean())
            if not case_level.empty else None
        ),
        "case_level_aggregation": "equal_metric_within_case_then_equal_case",
        "judge_errors_in_conditional_denominator": False,
        "judge_errors_in_end_to_end_denominator": True,
        "na_in_score_denominator": False,
        "zero_score_preserved": True,
        "cross_judge_score_difference": cross_judge_report[
            "cross_judge_score_difference"
        ],
        "cross_judge_pass_agreement": cross_judge_report[
            "cross_judge_pass_agreement"
        ],
        "cross_judge_rank_correlation": cross_judge_report[
            "cross_judge_rank_correlation"
        ],
        "internal_metric_definition_count": 0,
        "internal_authority_recomputation_count": 0,
        "internal_metric_definitions": 0,
        "internal_authority_recomputations": 0,
        "table_sha256": {name: sha256_file(path) for name, path in paths.items()},
        "forbidden_internal_column_count": 0,
    }
    write_json(aggregate / "manifest.json", manifest)
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    analyze_capability_results(args.input)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
