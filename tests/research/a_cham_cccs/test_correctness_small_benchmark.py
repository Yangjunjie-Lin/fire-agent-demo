from benchmarks.a_cham_cccs_v1.dataset import build_correctness_small
from benchmarks.a_cham_cccs_v1.runners.run import run_config


def test_gold_is_structurally_separate_and_oracle_generated():
    cases = build_correctness_small()
    assert {item.method_input.domain for item in cases} == {
        "fire_emergency_residual_planning",
        "industrial_robot_mission_residual_planning",
    }
    for case in cases:
        assert not hasattr(case.method_input, "gold")
        assert case.gold.state_count > 0
        assert case.gold.transition_count > 0


def test_oracle_and_reference_have_zero_correctness_small_mismatches():
    result = run_config(
        "correctness_small",
        ("A-CHAM-CCCS-Oracle", "A-CHAM-CCCS-Reference"),
    )
    assert result["mismatch_count"] == 0
    assert result["formal_result"] is False

