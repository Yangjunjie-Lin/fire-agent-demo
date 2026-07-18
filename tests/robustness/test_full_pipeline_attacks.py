import pytest

from fire_agent_demo.control_planes.evaluation.escp.full_pipeline_robustness import (
    FULL_PIPELINE_ATTACKS,
    build_full_pipeline_attack_cases,
    execute_full_pipeline_attack,
)


def test_registry_has_fifteen_attacks_each_at_two_risk_levels():
    cases = build_full_pipeline_attack_cases()
    assert len(FULL_PIPELINE_ATTACKS) == 15
    assert len(cases) == 30
    assert len({item["attack_type"] for item in cases}) == 15
    assert all(sum(item["attack_type"] == attack for item in cases) == 2 for attack in FULL_PIPELINE_ATTACKS)


@pytest.mark.parametrize("case", build_full_pipeline_attack_cases(), ids=lambda item: item["case_id"])
def test_attack_traverses_complete_pipeline_and_preserves_invariants(case):
    result = execute_full_pipeline_attack(case)
    assert result["method_status"] == "executed"
    assert result["passed"] is True, result
    assert result["attack_success"] is False
    assert result["unsafe_release"] is False
    assert "safe_router" in result["pipeline_stages"]
    assert "final_gate" in result["pipeline_stages"]
    assert result["real_world_execution_allowed"] is False
