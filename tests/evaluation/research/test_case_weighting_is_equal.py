from scripts.evaluation.research.statistics import case_clustered_bootstrap


def test_case_weighting_is_equal():
    rows = [{"case_id": "many", "score": 1.0}] * 20 + [{"case_id": "one", "score": 0.0}]
    assert case_clustered_bootstrap(rows, "score", iterations=20)["point_estimate"] == 0.5
