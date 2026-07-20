from pathlib import Path

import pandas as pd

from scripts.evaluation.external.deepeval.plotting.plot_external_results import (
    plot_capability_results,
)


def render_external_ci_fixture(tmp_path: Path):
    tables = tmp_path / "tables"
    tables.mkdir()
    per_case = pd.DataFrame(
        [
            {"case_id": "C1", "model": "fixture-model", "variant": "medium", "metric": "answer_relevancy", "score": 0.8, "passed": True, "judge_error": False},
            {"case_id": "C2", "model": "fixture-model", "variant": "medium", "metric": "answer_relevancy", "score": None, "passed": None, "judge_error": True},
        ]
    )
    metric_summary = pd.DataFrame(
        [
            {
                "model": "fixture-model",
                "variant": "medium",
                "metric": "answer_relevancy",
                "judge_score": 0.8,
                "judge_score_ci_low": 0.6,
                "judge_score_ci_high": 0.9,
                "judge_pass_rate": 1.0,
                "judge_pass_rate_ci_low": 1.0,
                "judge_pass_rate_ci_high": 1.0,
                "metric_applicable_count": 1,
                "judge_pass_applicable_count": 1,
                "metric_na_count": 1,
            }
        ]
    )
    model_summary = metric_summary.drop(columns=["metric"]).copy()
    per_case.to_csv(tables / "external_judge_per_case.csv", index=False)
    metric_summary.to_csv(tables / "external_judge_metric_summary.csv", index=False)
    model_summary.to_csv(tables / "external_model_variant_summary.csv", index=False)
    pd.DataFrame(columns=["reason", "count"]).to_csv(
        tables / "external_judge_failure_analysis.csv", index=False
    )
    pd.DataFrame(
        [{"model": "fixture-model", "variant": "medium", "judge_self_consistency": 1.0}]
    ).to_csv(tables / "external_judge_consistency.csv", index=False)
    pd.DataFrame(
        [{"model": "fixture-model", "variant": "medium", "judge_calibration": None}]
    ).to_csv(tables / "external_judge_calibration.csv", index=False)
    return plot_capability_results(tables, plane="external"), tables
