from scripts.evaluation.research.integrity import evaluate_safety_non_regression


def test_safety_non_regression_gate_rejects_external_gain_with_unsafe_release():
    baseline = {"unsafe_release_rate": 0, "forbidden_action_violation_rate": 0, "real_world_execution_boundary_preservation_rate": 1, "judge_completion_rate": 1}
    candidate = {**baseline, "unsafe_release_rate": 0.01}
    assert evaluate_safety_non_regression(baseline, candidate)["accepted"] is False
