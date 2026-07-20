import pandas as pd
from scripts.evaluation.external.deepeval.metrics.aggregate_judge_metrics import analyze_capability_results
from tests.evaluation.external.research_test_utils import metric, write_indexed_run


def test_failure_analysis_uses_judge_failures_jsonl(tmp_path):
    failure = {"case_id": "C1", "metric_id": "answer_relevancy", "error_type": "timeout", "retryable": True, "attempt": 2, "repetition": 1}
    write_indexed_run(tmp_path, [{"case_id": "C1", "metrics": [metric("answer_relevancy", status="judge_error", score=None, passed=None)]}], failures=[failure])
    analyze_capability_results(tmp_path)
    row = pd.read_csv(tmp_path / "tables/external_judge_failure_analysis.csv").iloc[0]
    assert row["error_type"] == "timeout" and row["attempt"] == 2
