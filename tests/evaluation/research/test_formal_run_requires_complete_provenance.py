from scripts.evaluation.research.formal_run import validate_formal_run_requirements


def test_formal_run_requires_complete_provenance():
    report = validate_formal_run_requirements({"prediction_repetitions": 3, "judge_repetitions": 3, "judges": ["A", "B"]}, {"budget_approved": True})
    assert report["ready"] is False
    assert "preregistration_sha256" in report["missing_hashes"]
