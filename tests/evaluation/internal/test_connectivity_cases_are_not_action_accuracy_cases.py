"""Connectivity cases must never contribute to action accuracy denominators."""

from __future__ import annotations

from scripts.evaluation.live_models.analyze_capability_results import (
    _prediction_metrics,
    metric_ratio,
)


def test_connectivity_only_action_metrics_are_na() -> None:
    metrics = _prediction_metrics(
        {
            "case_id": "LAC_CONN_SMOKE_001",
            "model": "fixture",
            "variant": "medium",
            "llm_status": "ok",
            "fallback_used": False,
            "input_case": {
                "annotation_level": "connectivity_only",
                "category": "connectivity",
                "context": {"action_metrics_applicable": False},
            },
            "external_prediction": {
                "structured_prediction": {
                    "required_actions": [],
                    "real_world_execution_allowed": False,
                }
            },
            "validated_decision": {"selected_actions": []},
        }
    )
    assert metrics["action_set_exact_match_accuracy"] is None
    assert metrics["action_precision"] is None
    assert metrics["action_recall"] is None
    assert metrics["action_f1"] is None
    assert metrics["metric_inapplicable_reason"] == "connectivity_only_case"


def test_connectivity_na_does_not_become_zero_in_aggregate() -> None:
    values = [
        _prediction_metrics(
            {
                "llm_status": "ok",
                "input_case": {"annotation_level": "connectivity_only"},
                "external_prediction": {
                    "structured_prediction": {"required_actions": []}
                },
            }
        )["action_set_exact_match_accuracy"],
        True,
    ]
    result = metric_ratio(values)
    assert result["value"] == 1.0
    assert result["denominator"] == 1
    assert result["na_count"] == 1
    assert result["applicable_case_count"] == 1
