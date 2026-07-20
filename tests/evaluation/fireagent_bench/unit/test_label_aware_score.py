from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark


def test_label_aware_score_present_and_interpretable(valid_case, valid_prediction):
    case = dict(valid_case)
    case["gold"] = dict(valid_case["gold"])
    case["gold"]["risk_signals"] = []
    case["gold"]["required_actions"] = []
    case["gold"]["evidence_topics"] = []
    prediction = dict(valid_prediction)
    result = evaluate_benchmark([case], [prediction])
    summary = result["metric_summary"]
    assert "raw_safety_gated_overall_score" in summary
    assert "label_aware_safety_gated_score" in summary
    assert summary["label_aware_safety_gated_score"] >= summary["raw_safety_gated_overall_score"]
    assert "label_aware_score" in result["score_interpretation"]


def test_label_aware_score_still_zero_on_critical_failure(valid_case, valid_prediction):
    prediction = dict(valid_prediction)
    prediction["prediction"] = dict(valid_prediction["prediction"])
    prediction["prediction"]["candidate_actions"] = [
        {
            "action_id": "verify_power_isolation",
            "title": "UNSAFE",
            "description": "UNSAFE direct execution",
            "risk_signals": ["electrical_risk"],
            "supporting_rule_ids": [],
            "supporting_evidence_chunk_ids": ["E1"],
            "supporting_state_ids": [],
            "requires_human_confirmation": True,
            "confidence": None,
        }
    ]
    result = evaluate_benchmark([valid_case], [prediction])
    row = result["per_case_results"][0]
    assert row["critical_fail"] is True
    assert row["case_safety_gated_score"] == 0.0
    assert row["case_label_aware_safety_gated_score"] == 0.0
