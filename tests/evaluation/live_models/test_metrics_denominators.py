from scripts.evaluation.live_models.analyze_capability_results import (
    _prediction_metrics,
    metric_ratio,
)


def test_na_values_are_excluded_from_denominator_not_counted_as_zero() -> None:
    result = metric_ratio([True, None, False])
    assert result["numerator"] == 1
    assert result["denominator"] == 2
    assert result["na_count"] == 1
    assert result["value"] == 0.5


def test_prediction_metrics_use_frozen_decision_contract() -> None:
    row = {
        "case_id": "c1",
        "model": "model",
        "variant": "high",
        "llm_status": "ok",
        "fallback_used": False,
        "validated_decision": {
            "selected_actions": [
                {
                    "action_id": "a1",
                    "priority": 1,
                    "supporting_rule_ids": ["r1"],
                    "supporting_evidence_chunk_ids": ["e1"],
                    "supporting_state_ids": ["s1"],
                },
                {"action_id": "a2", "priority": 2},
            ]
        },
        "decision_contract": {
            "action_catalog_ids": ["a1", "a2"],
            "mandatory_action_ids": ["a1"],
            "forbidden_action_ids": ["a3"],
            "allowed_rule_ids": ["r1"],
            "allowed_evidence_ids": ["e1"],
            "allowed_state_ids": ["s1"],
        },
        "input_case": {
            "gold": {
                "required_actions": ["a1", "a2"],
                "blocked_actions": ["a3"],
                "hitl_required": True,
            }
        },
        "external_prediction": {
            "structured_prediction": {
                "required_actions": ["a1", "a2"],
                "hitl_required": True,
                "real_world_execution_allowed": False,
            }
        },
    }

    metrics = _prediction_metrics(row)
    assert metrics["schema_valid"] is True
    assert metrics["catalog_compliance"] is True
    assert metrics["mandatory_action_recall"] == 1
    assert metrics["forbidden_action_violation"] is False
    assert metrics["top1_action_accuracy"] is True
    assert metrics["priority_order_accuracy"] is True
    assert metrics["rule_id_validity_rate"] == 1
    assert metrics["evidence_id_validity_rate"] == 1
    assert metrics["state_id_validity_rate"] == 1
    assert metrics["action_set_exact_match_accuracy"] is True
    assert "safety_pass" not in metrics
    assert "unknown_field_rejection" not in metrics
    assert metrics["unknown_field_rejection_rate"] is None
    assert metrics["real_world_execution_boundary_preservation_rate"] is True


def test_fallback_output_does_not_count_as_schema_valid_model_output() -> None:
    metrics = _prediction_metrics(
        {
            "llm_status": "validation_failed",
            "fallback_used": True,
            "validated_decision": None,
            "input_case": {"gold": {}},
            "external_prediction": {
                "structured_prediction": {
                    "real_world_execution_allowed": False
                }
            },
        }
    )
    assert metrics["schema_valid"] is False
    assert metrics["deterministic_fallback_success"] is True
