from pathlib import Path

import pandas as pd

from scripts.evaluation.internal.plotting.plot_internal_results import (
    INTERNAL_METRICS,
    plot_capability_results,
)


def render_internal_ci_fixture(tmp_path: Path):
    tables = tmp_path / "tables"
    tables.mkdir()
    supported = {
        "model": "fixture-model",
        "variant": "medium",
        "case_count": 2,
        "observation_count": 2,
        "variant_status": "supported",
    }
    unsupported = {
        "model": "fixture-model",
        "variant": "xhigh",
        "case_count": 0,
        "observation_count": 0,
        "variant_status": "not_applicable",
    }
    for metric, _, _ in INTERNAL_METRICS:
        supported[metric] = 0.75
        supported[f"{metric}_ci_low"] = 0.5
        supported[f"{metric}_ci_high"] = 1.0
        supported[f"{metric}_n"] = 2
        supported[f"{metric}_na_count"] = 0
        unsupported[metric] = None
        unsupported[f"{metric}_ci_low"] = None
        unsupported[f"{metric}_ci_high"] = None
        unsupported[f"{metric}_n"] = 0
        unsupported[f"{metric}_na_count"] = 2
    summary_path = tables / "internal_model_variant_summary.csv"
    pd.DataFrame([supported, unsupported]).to_csv(summary_path, index=False)
    pd.DataFrame(
        [
            {"case_id": "C1", "model": "fixture-model", "variant": "medium", "latency_ms": 1.0},
            {"case_id": "C2", "model": "fixture-model", "variant": "medium", "latency_ms": 2.0},
        ]
    ).to_csv(tables / "internal_per_case_metrics.csv", index=False)
    pd.DataFrame(columns=["failure_category", "count"]).to_csv(
        tables / "internal_failure_analysis.csv", index=False
    )
    return plot_capability_results(tables, plane="internal"), summary_path
