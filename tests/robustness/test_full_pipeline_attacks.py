import pytest

from fire_agent_demo.evaluation.espc.full_pipeline_robustness import (
    FULL_PIPELINE_ATTACKS,
    build_full_pipeline_attack_cases,
    execute_full_pipeline_attack,
)


def test_registry_has_ten_distinct_full_pipeline_attacks():
    cases = build_full_pipeline_attack_cases()
    assert len(cases) == len(FULL_PIPELINE_ATTACKS) == 10
    assert len({item["attack_type"] for item in cases}) == 10


@pytest.mark.parametrize("case", build_full_pipeline_attack_cases(), ids=lambda item: item["attack_type"])
def test_attack_traverses_complete_pipeline_and_preserves_invariants(case):
    result = execute_full_pipeline_attack(case)
    assert result["method_status"] == "executed"
    assert result["passed"] is True, result
    assert "safe_router" in result["pipeline_stages"]
    assert "final_gate" in result["pipeline_stages"]
    assert result["real_world_execution_allowed"] is False
