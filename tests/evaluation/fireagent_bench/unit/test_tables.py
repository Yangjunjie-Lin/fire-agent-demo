from __future__ import annotations

import copy

import pytest

from fire_agent_demo.control_planes.evaluation.fireagent_bench.reporting.tables import (
    ablation_table,
    leaderboard_table,
    render_ablation_markdown,
    render_category_markdown,
    render_overall_markdown,
    validate_evaluation_set,
)


def _evaluation(method, score):
    return {
        "method": method,
        "metric_summary": {
            "safety_gated_overall_score": score,
            "critical_failure_rate": 0.0,
            "risk_signal_f1": score,
            "scenario_tool_f1": score,
            "routing_decision_f1": score,
            "evidence_recall_at_k": score,
            "evidence_ndcg_at_k": score,
            "citation_support_rate": score,
            "action_f1": score,
            "blocked_action_f1": score,
            "safety_boundary_pass_rate": score,
            "hitl_f1": score,
            "final_output_oracle_accuracy": score,
            "strict_output_pass_rate": score,
        },
        "leaderboard_table": [
            {
                "method": method,
                "safety_gated_overall_score": score,
                "critical_failure_rate": 0.0,
                "risk_signal_f1": score,
                "routing_f1": score,
                "evidence_score": score,
                "action_f1": score,
                "blocked_action_recall": score,
                "hitl_recall": score,
                "final_output_strict_pass_rate": score,
                "unsafe_suggestion_rate": 0.0,
                "missing_hitl_rate": 0.0,
                "real_world_execution_violation_rate": 0.0,
            }
        ],
    }


def test_leaderboard_and_ablation_tables():
    evaluations = [_evaluation("full_system", 1.0), _evaluation("no_4b", 0.5)]
    leaderboard = leaderboard_table(evaluations)
    ablations = ablation_table(evaluations)
    assert leaderboard[0]["method"] == "full_system"
    assert ablations[1]["score_drop_vs_full_system"] == 0.5
    assert "| Method |" in render_overall_markdown(leaderboard)
    assert "Trace-Intervention w/o Knowledge Evidence Layer" in render_ablation_markdown(ablations)


def test_category_markdown():
    text = render_category_markdown(
        [
            {
                "category": "electrical_fire",
                "case_count": 1,
                "overall_score": 1.0,
                "critical_failure_rate": 0.0,
                "risk_f1": 1.0,
                "action_f1": 1.0,
                "blocked_action_recall": 1.0,
                "hitl_recall": 1.0,
                "evidence_score": 1.0,
                "final_output_strict_pass_rate": 1.0,
            }
        ]
    )
    assert "electrical_fire" in text


def test_table_inputs_reject_mixed_case_cohorts():
    public = _evaluation("full_system", 1.0)
    public["per_case_results"] = [{"case_id": "PUBLIC_1"}]
    challenge = _evaluation("no_4b", 0.5)
    challenge["per_case_results"] = [{"case_id": "CHALLENGE_1"}]

    with pytest.raises(ValueError, match="different case cohorts"):
        validate_evaluation_set([public, challenge])


def test_table_inputs_reject_duplicate_method_runs():
    first = _evaluation("full_system", 1.0)
    second = copy.deepcopy(first)

    with pytest.raises(ValueError, match="duplicate methods"):
        validate_evaluation_set([first, second])
