import pandas as pd
from scripts.evaluation.external.deepeval.metrics.aggregate_judge_metrics import analyze_capability_results
from tests.evaluation.external.research_test_utils import metric, write_indexed_run


def test_end_to_end_pass_rate_includes_errors(tmp_path):
    write_indexed_run(tmp_path, [{"case_id": "C1", "metrics": [metric("answer_relevancy")]}, {"case_id": "C2", "metrics": [metric("answer_relevancy", status="judge_error", score=None, passed=None)]}])
    analyze_capability_results(tmp_path)
    row = pd.read_csv(tmp_path / "tables/external_model_variant_summary.csv").iloc[0]
    assert row["conditional_judge_pass_rate"] == 1.0
    assert row["end_to_end_judge_pass_rate"] == 0.5
