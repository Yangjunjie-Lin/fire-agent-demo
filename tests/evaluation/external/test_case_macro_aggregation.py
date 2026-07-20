from scripts.evaluation.external.deepeval.metrics.aggregate_judge_metrics import _case_level_aggregate, _case_metric_aggregate
import pandas as pd


def test_case_macro_aggregation_equal_case_weight():
    rows = pd.DataFrame([
        {"model": "m", "variant": "v", "case_id": "A", "metric": "m1", "judge_attempted": True, "judge_completed": True, "judge_error": False, "not_applicable": False, "score": 1.0, "passed": True, "threshold": 0.7, "judge_self_consistency": None, "judge_pass_fraction": 1.0},
        *[{"model": "m", "variant": "v", "case_id": "B", "metric": f"m{i}", "judge_attempted": True, "judge_completed": True, "judge_error": False, "not_applicable": False, "score": 0.0, "passed": False, "threshold": 0.7, "judge_self_consistency": None, "judge_pass_fraction": 0.0} for i in range(3)],
    ])
    cases = _case_level_aggregate(_case_metric_aggregate(rows))
    assert cases["case_macro_judge_pass_rate"].mean() == 0.5
