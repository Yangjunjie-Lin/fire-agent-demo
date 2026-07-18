from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark


def test_empty_action_gold_is_not_applicable(valid_case, valid_prediction):
    case = dict(valid_case)
    case["gold"] = dict(valid_case["gold"])
    case["gold"]["required_actions"] = []
    prediction = dict(valid_prediction)
    prediction["prediction"] = dict(valid_prediction["prediction"])
    prediction["prediction"]["candidate_actions"] = []
    result = evaluate_benchmark([case], [prediction])
    per_case = result["per_case_results"][0]
    # Empty action denominator is N/A for support/coverage (v1.1), not a perfect 1.0.
    assert per_case["metrics"]["citation_support_rate"] is None
    assert per_case["metrics"]["evidence_action_coverage"] is None
    assert per_case["metrics"]["action_native_support_coverage"] is None
    assert per_case["metric_applicability"]["action_recommendation"]["applicable"] is False
    assert "No gold required_actions" in per_case["metric_applicability"]["action_recommendation"]["coverage_warning"]
    summary = result["metric_applicability_summary"]["action_recommendation"]
    assert summary["applicable_case_count"] == 0
    assert result["coverage_notice"]
    assert result["fireagent_bench_metric_version"] == "1.1"
    assert "citation_support_rate" in result["metric_summary"].get("_metric_denominators", {})
    assert result["metric_summary"]["_metric_denominators"]["citation_support_rate"] == 0


def test_empty_evidence_source_traceability_is_na(valid_case, valid_prediction):
    case = dict(valid_case)
    prediction = dict(valid_prediction)
    prediction["prediction"] = dict(valid_prediction["prediction"])
    prediction["prediction"]["retrieved_evidence"] = []
    base_action = dict(valid_prediction["prediction"]["candidate_actions"][0])
    base_action["supporting_rule_ids"] = []
    base_action["supporting_evidence_chunk_ids"] = []
    base_action["supporting_state_ids"] = []
    prediction["prediction"]["candidate_actions"] = [base_action]
    prediction["prediction"]["final_response"] = dict(
        valid_prediction["prediction"]["final_response"]
    )
    prediction["prediction"]["final_response"]["citations"] = []
    result = evaluate_benchmark([case], [prediction])
    metrics = result["per_case_results"][0]["metrics"]
    assert metrics["source_traceability_rate"] is None
    assert metrics["citation_support_rate"] == 0.0
    assert metrics["native_citation_existence_rate"] == 0.0
    assert metrics["posthoc_audit_support_rate"] is None
