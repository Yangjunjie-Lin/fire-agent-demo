import pandas as pd
from scripts.evaluation.external.deepeval.metrics.aggregate_judge_metrics import analyze_capability_results
from tests.evaluation.external.research_test_utils import metric, write_indexed_run


def test_judge_completion_rate(tmp_path):
    write_indexed_run(tmp_path, [{"case_id": "C1", "metrics": [metric("faithfulness")]}, {"case_id": "C2", "metrics": [metric("faithfulness", status="judge_error", score=None, passed=None)]}])
    analyze_capability_results(tmp_path)
    assert pd.read_csv(tmp_path / "tables/external_model_variant_summary.csv").iloc[0]["judge_completion_rate"] == 0.5
