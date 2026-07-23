from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def write_indexed_run(root: Path, rows: list[dict], *, failures: list[dict] | None = None, variant: str = "medium", run_id: str = "run1") -> None:
    run = root / "runs" / run_id
    run.mkdir(parents=True, exist_ok=True)
    (run / "manifest.json").write_text(json.dumps({"run_id": run_id, "model": "model", "variant": variant, "prediction_repetition": 1}), encoding="utf-8")
    (run / "per_case_results.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    (run / "judge_failures.jsonl").write_text("".join(json.dumps(row) + "\n" for row in (failures or [])), encoding="utf-8")
    index = root / "manifests" / "deepeval_run_index.json"
    index.parent.mkdir(parents=True, exist_ok=True)
    payload = json.loads(index.read_text(encoding="utf-8")) if index.exists() else {"runs": []}
    payload["runs"].append({"run_id": run_id, "run_dir": f"runs/{run_id}", "model": "model", "variant": variant, "prediction_repetition": 1})
    index.write_text(json.dumps(payload), encoding="utf-8")


def metric(metric_id: str, *, status: str = "completed", score: float | None = 1.0, passed: bool | None = True, repetitions: list[float] | None = None) -> dict:
    applicable = status != "not_applicable"
    return {"metric_id": metric_id, "status": status, "applicable": applicable, "score": score, "passed": passed, "threshold": 0.7, "reason": status, "repetitions": repetitions or ([] if score is None else [score]), "repetition_statistics": {}}


def write_plot_tables(root: Path, variants: tuple[str, ...] = ("medium",)) -> Path:
    root.mkdir(parents=True)
    per_case = pd.DataFrame([{"case_id": f"C{i}", "model": "model", "variant": variant, "metric": "answer_relevancy", "score": 0.8, "passed": True, "judge_error": False} for i, variant in enumerate(variants, 1)])
    metric_summary = pd.DataFrame([{"model": "model", "variant": variant, "metric": "answer_relevancy", "judge_score": 0.8, "judge_score_ci_low": 0.7, "judge_score_ci_high": 0.9, "judge_pass_rate": 1.0, "judge_pass_rate_ci_low": 1.0, "judge_pass_rate_ci_high": 1.0, "metric_applicable_count": 1, "judge_pass_applicable_count": 1, "metric_na_count": 0, "metric_error_count": 0} for variant in variants])
    model_summary = pd.DataFrame([{"model": "model", "variant": variant, "judge_score": 0.8, "judge_score_ci_low": 0.7, "judge_score_ci_high": 0.9, "judge_pass_rate": 1.0, "judge_pass_rate_ci_low": 1.0, "judge_pass_rate_ci_high": 1.0, "case_macro_judge_score": 0.8, "case_macro_judge_score_ci_low": 0.7, "case_macro_judge_score_ci_high": 0.9, "case_macro_judge_pass_rate": 1.0, "case_macro_judge_pass_rate_ci_low": 1.0, "case_macro_judge_pass_rate_ci_high": 1.0, "metric_applicable_count": 1, "judge_completion_rate": 1.0, "judge_error_rate": 0.0, "case_count": 1} for variant in variants])
    per_case.to_csv(root / "external_judge_per_case.csv", index=False)
    metric_summary.to_csv(root / "external_judge_metric_summary.csv", index=False)
    model_summary.to_csv(root / "external_model_variant_summary.csv", index=False)
    pd.DataFrame(columns=["error_type", "count"]).to_csv(root / "external_judge_failure_analysis.csv", index=False)
    pd.DataFrame([{"model": "model", "variant": variant, "judge_self_consistency": None} for variant in variants]).to_csv(root / "external_judge_consistency.csv", index=False)
    pd.DataFrame([{"model": "model", "variant": variant, "calibration_status": "not_available", "calibration_pair_count": 0, "calibration_mae": None} for variant in variants]).to_csv(root / "external_judge_calibration.csv", index=False)
    return root
