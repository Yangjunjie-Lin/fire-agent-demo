import pandas as pd
from scripts.evaluation.external.deepeval.metrics.aggregate_judge_metrics import analyze_capability_results
from tests.evaluation.external.research_test_utils import metric, write_indexed_run


def test_metric_zero_na_and_error_are_distinct(tmp_path):
    rows = [{"case_id": "C0", "metrics": [metric("answer_relevancy", score=0.0, passed=False)]}, {"case_id": "CN", "metrics": [metric("answer_relevancy", status="not_applicable", score=None, passed=None)]}, {"case_id": "CE", "metrics": [metric("answer_relevancy", status="judge_error", score=None, passed=None)]}]
    write_indexed_run(tmp_path, rows); analyze_capability_results(tmp_path)
    row = pd.read_csv(tmp_path / "tables/external_judge_metric_summary.csv").iloc[0]
    assert row["judge_score"] == 0.0
    assert row["n_na"] == 1 and row["n_error"] == 1 and row["n_completed"] == 1
