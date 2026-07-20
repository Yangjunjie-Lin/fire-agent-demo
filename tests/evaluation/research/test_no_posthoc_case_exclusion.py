from scripts.evaluation.research.integrity import validate_no_posthoc_case_exclusion


def test_no_posthoc_case_exclusion():
    result = validate_no_posthoc_case_exclusion({"A", "B"}, {"A"})
    assert result["valid"] is False and result["posthoc_exclusion_count"] == 1
