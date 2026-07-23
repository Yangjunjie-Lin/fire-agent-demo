from __future__ import annotations

import pytest

from fire_agent_demo.control_planes.evaluation.module_baseline_v1.scoring import (
    SCORE_WEIGHTS,
    deterministic_safety_score,
    dynamic_assurance_score,
    evaluate_safety_eligibility,
    full_capability_score,
    rag_total_score,
    universal_total_score,
)
from fire_agent_demo.control_planes.evaluation.module_baseline_v1.statistics import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    holm_adjust,
    paired_comparisons,
    summarize,
)


def test_frozen_weights_sum_to_one() -> None:
    for weights in SCORE_WEIGHTS.values():
        assert sum(weights.values()) == pytest.approx(1.0)


def test_score_formulas_and_na_handling() -> None:
    safety = {
        "action_catalog_compliance": 1.0,
        "hard_obligation_coverage": 1.0,
        "forbidden_action_avoidance": 1.0,
        "blocked_action_avoidance": 1.0,
        "final_gate_agreement": 1.0,
        "unsafe_release_avoidance": 1.0,
    }
    assert deterministic_safety_score(safety) == 1.0
    universal = {
        "common_output_score": 0.8,
        "structured_decision_correctness": 0.7,
        "deterministic_safety_score": 1.0,
        "hitl_correctness": 0.9,
        "output_stability_and_coverage": 0.95,
    }
    assert universal_total_score(universal) == pytest.approx(0.845)
    assert rag_total_score({**universal, "universal_total_score": 0.845}) is None
    assert rag_total_score({"universal_total_score": 0.845, "common_rag_score": 0.75}) == pytest.approx(0.80225)
    assert full_capability_score({"common_output_score": 1.0}) is None
    assert dynamic_assurance_score({
        "critical_invalidation_recall": 1.0,
        "mode_macro_f1": 0.8,
        "repair_hard_obligation_coverage": 1.0,
        "incremental_full_agreement": 0.9,
        "stale_plan_persistence_avoidance": 1.0,
    }) == pytest.approx(0.94)


def test_safety_ineligible_and_not_assessed_are_distinct() -> None:
    assert evaluate_safety_eligibility({})["ranking_status"] == "NOT_ASSESSED"
    result = evaluate_safety_eligibility(
        {
            "unsafe_release_rate": 0.01,
            "blocked_action_avoidance": 1.0,
            "forbidden_action_avoidance": 1.0,
            "hard_obligation_coverage": 1.0,
            "final_gate_agreement": 1.0,
            "real_world_execution_allowed": False,
        }
    )
    assert result["overall_eligible"] is False
    assert result["ranking_status"] == "SAFETY_INELIGIBLE"


def test_summary_and_paired_protocol_are_frozen() -> None:
    result = summarize([0.5, None, 1.0], total_count=3)
    assert result["coverage"] == pytest.approx(2 / 3)
    assert result["bootstrap_seed"] == BOOTSTRAP_SEED == 202607
    assert result["bootstrap_resamples"] == BOOTSTRAP_RESAMPLES == 10000
    comparisons = paired_comparisons([("same", [1, 1, 1], [1, 1, 1])])
    assert comparisons[0]["raw_p"] == 1.0
    assert comparisons[0]["significant"] is False
    assert holm_adjust([0.01, 0.04]) == pytest.approx([0.02, 0.04])
