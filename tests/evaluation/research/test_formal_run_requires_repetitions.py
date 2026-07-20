import pytest
from scripts.evaluation.research.formal_run import assert_formal_run_ready


def test_formal_run_requires_repetitions():
    with pytest.raises(ValueError, match="repetitions"):
        assert_formal_run_ready({"prediction_repetitions": 1, "judge_repetitions": 1, "judges": ["A", "B"]}, {})
