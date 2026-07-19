"""Missing action Gold must be N/A, never treated as an empty-set match."""

from __future__ import annotations

from scripts.evaluation.live_models.analyze_capability_results import (
    _prediction_metrics,
    metric_ratio,
)


def test_missing_action_gold_is_na_not_empty_match() -> None:
    metrics = _prediction_metrics(
        {
            "case_id": "missing-gold",
            "model": "fixture",
            "variant": "high",
            "llm_status": "ok",
            "fallback_used": False,
            "input_case": {
                "annotation_level": "action_level_gold",
                "gold": {},  # no required_action_ids / required_actions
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
    assert metrics["missing_action_gold"] is True
    assert metrics["explicit_empty_action_set"] is False
    assert metrics["action_set_exact_match_accuracy"] is None
    assert metrics["action_precision"] is None
    assert metrics["action_recall"] is None


def test_legacy_absent_required_actions_is_missing_gold() -> None:
    metrics = _prediction_metrics(
        {
            "llm_status": "ok",
            "input_case": {"gold": {"hitl_required": True}},
            "external_prediction": {
                "structured_prediction": {"required_actions": []}
            },
        }
    )
    assert metrics["missing_action_gold"] is True
    assert metrics["action_set_exact_match_accuracy"] is None


def test_missing_gold_count_is_reported_in_metric_ratio() -> None:
    result = metric_ratio([None, True, None], missing_gold_count=2)
    assert result["value"] == 1.0
    assert result["denominator"] == 1
    assert result["na_count"] == 2
    assert result["missing_gold_count"] == 2
    assert result["applicable_case_count"] == 1
