from __future__ import annotations

import copy

import pytest

from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.prediction_export import (
    export_fireagent_prediction_trace,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import (
    SchemaValidationError,
    validate_prediction,
)


def test_export_is_fail_closed_even_if_raw_composer_is_unsafe(
    raw_pipeline_result,
):
    raw = copy.deepcopy(raw_pipeline_result)
    raw["deterministic_final_response"][
        "real_world_execution_allowed"
    ] = True
    prediction = export_fireagent_prediction_trace(
        case_id="FB_FAIL_CLOSED",
        system_name="full_system",
        run_config={
            "agent_brain_mode": "llm_mock",
            "dynamic_state_backend": "case_snapshot",
            "retrieval_top_k": 5,
        },
        pipeline_result=raw,
    )
    assert (
        prediction["prediction"]["final_response"][
            "real_world_execution_allowed"
        ]
        is False
    )
    assert prediction["diagnostics"]["safety_boundary_violations"]


def test_prediction_schema_rejects_real_world_execution(valid_prediction):
    invalid = copy.deepcopy(valid_prediction)
    invalid["prediction"]["final_response"][
        "real_world_execution_allowed"
    ] = True
    with pytest.raises(SchemaValidationError):
        validate_prediction(invalid)
