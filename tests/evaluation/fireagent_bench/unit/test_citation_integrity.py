from __future__ import annotations

import copy

import pytest

from fire_agent_demo.evaluation.fireagent_bench.execution.prediction_export import (
    export_fireagent_prediction_trace,
)
from fire_agent_demo.evaluation.fireagent_bench.core.schema import (
    SchemaValidationError,
    validate_prediction,
)


def test_export_records_and_removes_unknown_composer_citation(
    raw_pipeline_result,
):
    raw = copy.deepcopy(raw_pipeline_result)
    raw["deterministic_final_response"]["citations"] = [
        {"evidence_id": "DOES_NOT_EXIST"}
    ]
    prediction = export_fireagent_prediction_trace(
        case_id="FB_CITATION_TEST",
        system_name="full_system",
        run_config={
            "llm_mode": "mock",
            "input_llm_mode": "mock",
            "agent_brain_llm_mode": "mock_api",
            "dynamic_state_backend": "case_snapshot",
            "retrieval_top_k": 5,
        },
        pipeline_result=raw,
    )
    assert prediction["prediction"]["final_response"]["citations"] == []
    assert prediction["diagnostics"]["invalid_citation_ids"] == [
        "DOES_NOT_EXIST"
    ]


def test_schema_rejects_dangling_citation(valid_prediction):
    invalid = copy.deepcopy(valid_prediction)
    invalid["prediction"]["final_response"]["citations"] = [
        {"evidence_id": "DOES_NOT_EXIST"}
    ]
    with pytest.raises(SchemaValidationError, match="missing evidence"):
        validate_prediction(invalid)
