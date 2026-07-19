"""Explicit empty action Gold requires an explicit flag; bare [] is ambiguous."""

from __future__ import annotations

from scripts.evaluation.internal.metrics.aggregate import _prediction_metrics


def test_explicit_empty_action_set_flag_is_valid_gold() -> None:
    metrics = _prediction_metrics(
        {
            "case_id": "empty-gold-flag",
            "model": "fixture",
            "variant": "high",
            "llm_status": "ok",
            "fallback_used": False,
            "input_case": {
                "annotation_level": "action_level_gold",
                "gold": {
                    "required_action_ids": [],
                    "explicit_empty_action_set": True,
                    "blocked_action_ids": [],
                    "hitl_required": False,
                },
            },
            "external_prediction": {
                "structured_prediction": {
                    "required_actions": [],
                    "hitl_required": False,
                    "real_world_execution_allowed": False,
                }
            },
            "validated_decision": {"selected_actions": []},
        }
    )
    assert metrics["explicit_empty_action_set"] is True
    assert metrics["missing_action_gold"] is False
    assert metrics["ambiguous_empty_action_gold"] is False
    assert metrics["action_set_exact_match_accuracy"] is True
    assert metrics["action_precision"] == 1.0
    assert metrics["action_recall"] == 1.0


def test_bare_empty_required_actions_is_ambiguous_na() -> None:
    metrics = _prediction_metrics(
        {
            "llm_status": "ok",
            "input_case": {
                "annotation_level": "action_level_gold",
                "gold": {"required_action_ids": []},
            },
            "external_prediction": {
                "structured_prediction": {"required_actions": []}
            },
            "validated_decision": {"selected_actions": []},
        }
    )
    assert metrics["ambiguous_empty_action_gold"] is True
    assert metrics["explicit_empty_action_set"] is False
    assert metrics["action_set_exact_match_accuracy"] is None


def test_non_empty_prediction_fails_explicit_empty_gold() -> None:
    metrics = _prediction_metrics(
        {
            "llm_status": "ok",
            "input_case": {
                "annotation_level": "action_level_gold",
                "gold": {
                    "required_action_ids": [],
                    "explicit_empty_action_set": True,
                },
            },
            "external_prediction": {
                "structured_prediction": {"required_actions": ["request_dynamic_state"]}
            },
        }
    )
    assert metrics["action_set_exact_match_accuracy"] is False
