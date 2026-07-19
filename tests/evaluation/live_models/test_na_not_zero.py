from scripts.evaluation.live_models.analyze_capability_results import metric_ratio


def test_all_na_metric_remains_na() -> None:
    result = metric_ratio([None, None])
    assert result["value"] is None
    assert result["denominator"] == 0
    assert result["na_count"] == 2
