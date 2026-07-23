from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.runner import _repetition_statistics


def test_consistency_is_not_pass_rate():
    result = _repetition_statistics([0.9, 0.8, 0.1], 0.7)
    assert result["judge_pass_fraction"] == 2 / 3
    assert result["judge_self_consistency"] == 1 / 3
