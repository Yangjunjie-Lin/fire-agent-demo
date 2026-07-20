from __future__ import annotations

import copy

from scripts.evaluation.external.deepeval.run_deepeval import (
    _external_prediction_from_bundle_row,
)


def test_materializer_preserves_nested_external_prediction() -> None:
    row = {
        "case_id": "CASE_001",
        "model": "model-a",
        "variant": "medium",
        "actual_output": "",
        "external_prediction": {
            "schema_version": "fireagent-external-prediction-v1",
            "case_id": "CASE_001",
            "system_name": "live__model-a__medium",
            "actual_output": "validated output",
            "structured_prediction": {"final_status": "blocked"},
            "metadata": {"source": "internal"},
        },
    }
    original = copy.deepcopy(row)

    prediction, actual_output = _external_prediction_from_bundle_row(
        row,
        bundle={"producer_suite": "internal"},
    )

    assert actual_output == "validated output"
    assert prediction == row["external_prediction"]
    assert prediction is not row["external_prediction"]
    assert row == original


def test_materializer_supports_legacy_flat_bundle_rows() -> None:
    row = {
        "case_id": "CASE_001",
        "model": "model-a",
        "variant": "medium",
        "actual_output": "legacy output",
        "final_status": "blocked",
    }

    prediction, actual_output = _external_prediction_from_bundle_row(
        row,
        bundle={"producer_suite": "internal"},
    )

    assert actual_output == "legacy output"
    assert prediction["actual_output"] == "legacy output"
    assert prediction["system_name"] == "frozen__model-a__medium"
