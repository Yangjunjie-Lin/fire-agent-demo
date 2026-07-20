from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.module_tracks.metrics_common import (
    count_rate,
    format_metric,
    mean_metric,
    metric_result,
)


def test_zero_denominator_returns_na_not_perfect_score():
    result = metric_result(numerator=0, denominator=0, applicable_case_count=0)

    assert result["status"] == "n/a"
    assert result["value"] is None
    assert result["value"] != 1.0
    assert format_metric(result) == "N/A"


def test_count_rate_zero_total_returns_na_not_one():
    result = count_rate(0, 0)

    assert result["status"] == "n/a"
    assert result["value"] is None
    assert result["denominator"] == 0.0


def test_mean_metric_empty_values_returns_na_not_one():
    result = mean_metric([])

    assert result["status"] == "n/a"
    assert result["value"] is None
    assert result["applicable_case_count"] == 0
