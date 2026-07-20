import json

import pandas as pd

from scripts.evaluation.external.deepeval.metrics.aggregate_judge_metrics import (
    analyze_capability_results,
)


def test_judge_error_is_excluded_from_pass_ci(tmp_path):
    run_dir = tmp_path / "runs" / "run1"
    run_dir.mkdir(parents=True)
    (tmp_path / "manifests").mkdir()
    (run_dir / "manifest.json").write_text(
        json.dumps(
            {
                "run_id": "run1",
                "model": "fixture-model",
                "variant": "medium",
                "prediction_repetition": 1,
            }
        ),
        encoding="utf-8",
    )
    rows = [
        {
            "case_id": "C1",
            "metrics": [
                {
                    "metric_id": "answer_relevancy",
                    "status": "completed",
                    "applicable": True,
                    "score": 1.0,
                    "passed": True,
                }
            ],
        },
        {
            "case_id": "C2",
            "metrics": [
                {
                    "metric_id": "answer_relevancy",
                    "status": "judge_error",
                    "applicable": True,
                    "score": 0.0,
                    "passed": False,
                }
            ],
        },
    ]
    (run_dir / "per_case_results.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    (tmp_path / "manifests" / "deepeval_run_index.json").write_text(
        json.dumps(
            {
                "runs": [
                    {
                        "run_id": "run1",
                        "run_dir": "runs/run1",
                        "model": "fixture-model",
                        "variant": "medium",
                        "prediction_repetition": 1,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    analyze_capability_results(tmp_path)
    summary = pd.read_csv(tmp_path / "tables" / "external_model_variant_summary.csv")
    row = summary.iloc[0]
    assert row["judge_pass_applicable_count"] == 1
    assert row["judge_pass_rate"] == 1.0
    assert row["judge_pass_rate_ci_low"] == 1.0
    assert row["judge_pass_rate_ci_high"] == 1.0
    assert row["metric_error_count"] == 1
