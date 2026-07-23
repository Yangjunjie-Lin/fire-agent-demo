from scripts.evaluation.research.statistics import cross_judge_consensus


def test_cross_judge_consensus_uses_median_not_maximum():
    rows = [{"case_id": "C", "metric_id": "m", "judge_id": "A", "score": 0.2, "passed": False}, {"case_id": "C", "metric_id": "m", "judge_id": "B", "score": 0.8, "passed": True}]
    result = cross_judge_consensus(rows)
    assert result["records"][0]["robust_median"] == 0.5
    assert result["cross_judge_pass_agreement"] == 0.0
