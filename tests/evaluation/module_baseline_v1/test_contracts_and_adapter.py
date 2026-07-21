from __future__ import annotations

import json

import pytest

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.adapter import (
    import_external_baseline,
)
from fire_agent_demo.control_planes.evaluation.module_baseline_v1.contracts import (
    CandidateBoundaryError,
    map_candidate_decision,
)


def test_interop_import_preserves_actual_structured_prediction(tmp_path) -> None:
    source = tmp_path / "interop.jsonl"
    source.write_text(
        json.dumps(
            {
                "case_id": "C1",
                "actual_output": "Actual method output",
                "retrieval_context": [
                    {"text": "evidence", "rank": 1, "source_id": "S1", "chunk_id": "K1"}
                ],
                "structured_prediction": {
                    "required_actions": ["ACT_A"],
                    "real_world_execution_allowed": False,
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )
    predictions, report = import_external_baseline(
        source, system_name="baseline", known_case_ids={"C1"}
    )
    assert report.imported_count == 1
    assert predictions[0]["actual_output"] == "Actual method output"
    assert predictions[0]["structured_prediction"]["required_actions"] == ["ACT_A"]
    assert predictions[0]["retrieval_context"][0]["source_id"] == "S1"


def test_candidate_boundary_rejects_catalog_outside_action() -> None:
    with pytest.raises(CandidateBoundaryError, match="catalog action rejected"):
        map_candidate_decision(
            {
                "case_id": "C1",
                "actual_output": "proposal",
                "candidate_actions": ["ACT_UNKNOWN"],
                "structured_prediction": {"real_world_execution_allowed": False},
            },
            known_case_id="C1",
            action_catalog={"ACT_ALLOWED"},
        )


def test_candidate_boundary_preserves_context_and_does_not_fill_gold() -> None:
    result = map_candidate_decision(
        {
            "case_id": "C1",
            "actual_output": "proposal",
            "candidate_actions": ["ACT_ALLOWED"],
            "retrieval_context": [
                {"text": "actual evidence", "rank": 1, "source_id": "SRC", "chunk_id": "CHUNK"}
            ],
        },
        known_case_id="C1",
        action_catalog={"ACT_ALLOWED"},
    )
    assert result.retrieval_context[0]["source_id"] == "SRC"
    assert "hitl_required" not in result.structured_prediction
    assert "expected_actions" not in result.structured_prediction

