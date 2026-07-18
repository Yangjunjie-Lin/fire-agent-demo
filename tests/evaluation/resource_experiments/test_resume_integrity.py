from __future__ import annotations

import pytest

from fire_agent_demo.control_planes.evaluation.resource_experiments.resume_integrity import (
    ResumeIntegrityError,
    validate_resume_integrity,
)


def test_missing_formal_prediction_fails() -> None:
    with pytest.raises(ResumeIntegrityError) as exc_info:
        validate_resume_integrity(
            completed_execution_ids=["formal::A::rep_0"],
            failed_execution_ids=[],
            execution_order=["formal::A::rep_0"],
            predictions_by_execution_id=[],
        )

    assert exc_info.value.report.missing_predictions == ["formal::A::rep_0"]


def test_warmup_ok_without_prediction() -> None:
    report = validate_resume_integrity(
        completed_execution_ids=["warmup::A::0", "formal::A::rep_0"],
        failed_execution_ids=[],
        execution_order=["warmup::A::0", "formal::A::rep_0"],
        predictions_by_execution_id=[
            {"execution_id": "formal::A::rep_0", "repetition_index": 0}
        ],
        warmup_execution_ids=["warmup::A::0"],
    )

    assert report.passed is True


def test_orphan_prediction_fails() -> None:
    with pytest.raises(ResumeIntegrityError) as exc_info:
        validate_resume_integrity(
            completed_execution_ids=["formal::A::rep_0"],
            failed_execution_ids=[],
            execution_order=["formal::A::rep_0"],
            predictions_by_execution_id=[
                {"execution_id": "formal::A::rep_0", "repetition_index": 0},
                {"execution_id": "formal::B::rep_0", "repetition_index": 0},
            ],
        )

    assert exc_info.value.report.orphan_predictions == ["formal::B::rep_0"]


def test_duplicate_prediction_execution_ids_fail() -> None:
    with pytest.raises(ResumeIntegrityError) as exc_info:
        validate_resume_integrity(
            completed_execution_ids=["formal::A::rep_0"],
            failed_execution_ids=[],
            execution_order=["formal::A::rep_0"],
            predictions_by_execution_id=[
                {"execution_id": "formal::A::rep_0", "repetition_index": 0},
                {"execution_id": "formal::A::rep_0", "repetition_index": 0},
            ],
        )

    assert exc_info.value.report.duplicate_execution_ids == ["formal::A::rep_0"]

