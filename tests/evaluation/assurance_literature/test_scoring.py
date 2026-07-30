from __future__ import annotations

import pytest

from fire_agent_demo.control_planes.evaluation.assurance_literature_v1.scoring import (
    CAPABILITIES,
    capability_coverage_ratio,
    score_method,
)


def _coverage(status: str = "NOT_IMPLEMENTED"):
    return {name: {"status": status, "value": None if status == "NOT_IMPLEMENTED" else {"implemented": True}} for name in CAPABILITIES}


def test_capability_coverage_weights_and_na_exclusion():
    coverage = _coverage()
    coverage["Dependency Representation"] = {"status": "NATIVE", "value": {"implemented": True}}
    coverage["Alternative Support"] = {"status": "ADAPTED", "value": {"implemented": True}}
    coverage["Conflict Handling"] = {"status": "PARTIAL", "value": {"implemented": True}}
    expected = (1.0 + 0.75 + 0.5) / 17
    assert capability_coverage_ratio(coverage) == pytest.approx(expected)
    coverage["Release Control"] = {"status": "NOT_APPLICABLE", "value": None, "reason": "paper explicitly has no release stage"}
    assert capability_coverage_ratio(coverage) == pytest.approx((1.0 + 0.75 + 0.5) / 16)


def test_not_applicable_requires_reason():
    coverage = _coverage()
    coverage["Release Control"] = {"status": "NOT_APPLICABLE", "value": None}
    with pytest.raises(ValueError):
        capability_coverage_ratio(coverage)


def test_missing_semantic_evidence_does_not_become_zero():
    coverage = _coverage()
    coverage["Dependency Representation"] = {"status": "NATIVE", "value": {"implemented": True}}
    result = score_method("generic_tms", coverage, paper_toy_score=1.0, semantic_output_score=None)
    assert result["semantic_output_score"] is None
    assert result["full_lifecycle_score"] is None
    assert result["eligibility"] == "NOT_ELIGIBLE_FORMAL_RANKING"
    assert result["coverage_adjusted_research_score"] == pytest.approx(result["capability_coverage"])

