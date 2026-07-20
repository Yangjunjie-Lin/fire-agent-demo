from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.runner import _repetition_statistics


def test_single_repetition_consistency_is_na():
    result = _repetition_statistics([0.9], 0.7)
    assert result["judge_self_consistency"] is None
    assert result["consistency_status"] == "not_applicable"
    assert result["consistency_reason"] == "insufficient_judge_repetitions"
