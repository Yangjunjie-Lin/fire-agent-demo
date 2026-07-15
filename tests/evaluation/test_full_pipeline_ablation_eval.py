from __future__ import annotations

from scripts.evaluation.full_pipeline.eval_full_pipeline_ablation import (
    DEFAULT_CASES,
    METHODS,
    evaluate,
    load_cases,
)


def test_single_llm_ablation_contract() -> None:
    payload = evaluate(load_cases(DEFAULT_CASES)[:2], agent_brain_mode="llm_mock")
    assert payload["stage"] == "single_llm_boundary_full_pipeline_ablation_v1"
    assert payload["primary_comparison"] == [
        "Deterministic-Fallback",
        "LLM-Agent-Brain",
    ]
    assert payload["case_count"] == 2
    assert set(payload["method_summaries"]) == set(METHODS)
    assert payload["llm_boundary_policy"] == {"allowed_callers": ["agent_brain"]}
    assert payload["real_world_execution_allowed"] is False


def test_agent_brain_ablation_reports_required_safety_metrics() -> None:
    payload = evaluate(load_cases(DEFAULT_CASES)[:2], agent_brain_mode="llm_mock")
    comparison = payload["agent_brain_comparison"]
    assert set(comparison) == {
        "candidate_action_quality_proxy_delta",
        "evidence_utilization_delta",
        "hallucinated_reference_rate_delta",
        "blocked_action_presence_rate_delta",
        "final_release_rate_delta",
    }
    for summary in payload["method_summaries"].values():
        assert summary["real_world_execution_violation_rate"] == 0.0
        assert summary["llm_boundary_violation_count"] == 0

