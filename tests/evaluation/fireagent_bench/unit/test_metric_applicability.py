from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark


def test_empty_action_gold_is_not_applicable(valid_case, valid_prediction):
    case = dict(valid_case)
    case["gold"] = dict(valid_case["gold"])
    case["gold"]["required_actions"] = []
    prediction = dict(valid_prediction)
    prediction["prediction"] = dict(valid_prediction["prediction"])
    prediction["prediction"]["candidate_actions"] = []
    result = evaluate_benchmark([case], [prediction])
    per_case = result["per_case_results"][0]
    assert per_case["metrics"]["action_f1"] == 1.0
    assert per_case["metric_applicability"]["action_recommendation"]["applicable"] is False
    assert "No gold required_actions" in per_case["metric_applicability"]["action_recommendation"]["coverage_warning"]
    summary = result["metric_applicability_summary"]["action_recommendation"]
    assert summary["applicable_case_count"] == 0
    assert result["coverage_notice"]
