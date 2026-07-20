from scripts.evaluation.research.statistics import case_clustered_bootstrap


def test_case_clustered_bootstrap_uses_cases():
    rows = [{"case_id": "A", "value": 1.0}] * 10 + [{"case_id": "B", "value": 0.0}]
    result = case_clustered_bootstrap(rows, "value", iterations=100)
    assert result["point_estimate"] == 0.5 and result["n_cases"] == 2
