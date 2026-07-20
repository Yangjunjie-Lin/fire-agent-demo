"""Aggregate External DeepEval Judge artifacts through the canonical run index."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping

import pandas as pd

from fire_agent_demo.shared.evaluation_primitives import (
    sha256_file,
    utc_now,
    write_json,
)
from fire_agent_demo.shared.evaluation_primitives.confidence_intervals import bootstrap_mean_ci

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


def _metric_rows(root: Path) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    index_path, records = _load_index(root)
    rows: list[dict[str, Any]] = []
    case_rows: list[dict[str, Any]] = []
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
        for case_result in _read_jsonl(result_path):
            case_id = str(case_result.get("case_id") or "")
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
                stats = metric.get("repetition_statistics") or {}
                rows.append({
                    "case_id": case_id,
                    "model": model,
                    "variant": variant,
                    "repetition": repetition,
                    "run_id": str(record.get("run_id") or manifest.get("run_id") or ""),
                    "metric": metric_id,
                    "metric_id": metric_id,
                    "applicable": bool(metric.get("applicable")),
                    "score": metric.get("score") if completed else None,
                    "passed": metric.get("passed") if completed else None,
                    "judge_error": metric.get("status") == "judge_error",
                    "threshold": metric.get("threshold"),
                    "reason": metric.get("reason"),
                    "repetitions": json.dumps(metric.get("repetitions") or []),
                    "median": stats.get("median"),
                    "standard_deviation": stats.get("standard_deviation"),
                    "pass_agreement": stats.get("pass_agreement"),
                })
    metadata = {
        "run_index_path": index_path.as_posix(),
        "indexed_run_count": len(records),
        "resolved_run_count": resolved_count,
        "missing_run_count": missing_count,
        "judge_case_result_count": len(case_rows),
        "judge_metric_result_count": len(rows),
        "judge_error_count": sum(bool(row["judge_error"]) for row in rows),
    }
    return metadata, case_rows, rows


def _write(frame: pd.DataFrame, name: str, root: Path) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    return path


def analyze_capability_results(input_root: str | Path) -> dict[str, Any]:
    root = Path(input_root)
    metadata, case_rows, rows = _metric_rows(root)
    if not rows:
        raise ValueError("External Judge metric result count is zero")
    tables = root / "tables"
    aggregate = root / "aggregate"
    per_case = pd.DataFrame(rows)
    metric_summary_rows: list[dict[str, Any]] = []
    for (model, variant, metric), group in per_case.groupby(["model", "variant", "metric"], dropna=False):
        scores = pd.to_numeric(group["score"], errors="coerce").dropna().astype(float).tolist()
        passes = pd.to_numeric(group["passed"], errors="coerce").dropna().astype(float).tolist()
        score_mean, score_ci_low, score_ci_high = bootstrap_mean_ci(scores)
        pass_mean, pass_ci_low, pass_ci_high = bootstrap_mean_ci(passes)
        metric_summary_rows.append({
            "model": model,
            "variant": variant,
            "metric": metric,
            "metric_id": metric,
            "metric_applicable_count": len(scores),
            "metric_na_count": int(group["score"].isna().sum()),
            "metric_error_count": int(group["judge_error"].sum()),
            "median_score": float(pd.Series(scores).median()) if scores else None,
            "judge_score": score_mean,
            "judge_score_ci_low": score_ci_low,
            "judge_score_ci_high": score_ci_high,
            "judge_pass_rate": pass_mean,
            "judge_pass_rate_ci_low": pass_ci_low,
            "judge_pass_rate_ci_high": pass_ci_high,
            "judge_pass_applicable_count": len(passes),
            "judge_error_rate": float(group["judge_error"].mean()) if len(group) else None,
        })
    metric_summary = pd.DataFrame(metric_summary_rows)
    model_rows: list[dict[str, Any]] = []
    for (model, variant), group in per_case.groupby(["model", "variant"], dropna=False):
        scores = pd.to_numeric(group["score"], errors="coerce").dropna().astype(float).tolist()
        passes = pd.to_numeric(group["passed"], errors="coerce").dropna().astype(float).tolist()
        score_mean, score_ci_low, score_ci_high = bootstrap_mean_ci(scores)
        pass_mean, pass_ci_low, pass_ci_high = bootstrap_mean_ci(passes)
        model_rows.append({
            "model": model,
            "variant": variant,
            "case_count": int(group["case_id"].nunique()),
            "observation_count": int(len(group)),
            "judge_score": score_mean,
            "judge_score_ci_low": score_ci_low,
            "judge_score_ci_high": score_ci_high,
            "judge_pass_rate": pass_mean,
            "judge_pass_rate_ci_low": pass_ci_low,
            "judge_pass_rate_ci_high": pass_ci_high,
            "judge_pass_applicable_count": len(passes),
            "judge_error_rate": float(group["judge_error"].mean()) if len(group) else None,
            "metric_applicable_count": len(scores),
            "metric_na_count": int(group["score"].isna().sum()),
            "metric_error_count": int(group["judge_error"].sum()),
            "judge_self_consistency": float(pd.to_numeric(group["pass_agreement"], errors="coerce").dropna().mean()) if group["pass_agreement"].notna().any() else None,
            "judge_human_agreement": None,
            "judge_calibration": None,
        })
    model_summary = pd.DataFrame(model_rows)
    failures = (
        per_case[per_case["judge_error"]]
        .groupby(["model", "variant", "reason"], dropna=False)
        .size()
        .reset_index(name="count")
        if per_case["judge_error"].any()
        else pd.DataFrame(columns=["model", "variant", "reason", "count"])
    )
    consistency = model_summary[["model", "variant", "judge_self_consistency"]].copy()
    calibration = model_summary[["model", "variant", "judge_calibration"]].copy()

    paths = {
        "external_judge_per_case.csv": _write(per_case, "external_judge_per_case.csv", tables),
        "external_judge_metric_summary.csv": _write(metric_summary, "external_judge_metric_summary.csv", tables),
        "external_model_variant_summary.csv": _write(model_summary, "external_model_variant_summary.csv", tables),
        "external_judge_failure_analysis.csv": _write(failures, "external_judge_failure_analysis.csv", tables),
        "external_judge_consistency.csv": _write(consistency, "external_judge_consistency.csv", tables),
        "external_judge_calibration.csv": _write(calibration, "external_judge_calibration.csv", tables),
    }
    for name, path in list(paths.items()):
        _write(pd.read_csv(path), name, aggregate)

    all_columns = set().union(*(set(frame.columns) for frame in (per_case, metric_summary, model_summary, failures, consistency, calibration)))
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
        "schema_version": "external-deepeval-aggregate-v2",
        "plane": "external",
        "created_at": utc_now(),
        **metadata,
        "aggregate_nonempty": True,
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
