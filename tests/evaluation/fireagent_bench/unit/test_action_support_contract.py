from __future__ import annotations

import copy

from fire_agent_demo.evaluation.fireagent_bench.execution.prediction_export import (
    export_fireagent_prediction_trace,
)


def _export(raw):
    return export_fireagent_prediction_trace(
        case_id="FB_ACTION_TEST",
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


def test_action_and_blocked_action_support_fields(raw_pipeline_result):
    prediction = _export(raw_pipeline_result)
    action = prediction["prediction"]["candidate_actions"][0]
    blocked = prediction["prediction"]["blocked_actions"][0]
    assert action.keys() >= {
        "action_id",
        "supporting_rule_ids",
        "supporting_evidence_chunk_ids",
        "supporting_state_ids",
    }
    assert blocked.keys() >= {
        "blocked_action_id",
        "supporting_rule_ids",
        "supporting_evidence_chunk_ids",
        "supporting_state_ids",
    }


def test_dangling_action_support_is_diagnostic_not_fabricated(
    raw_pipeline_result,
):
    raw = copy.deepcopy(raw_pipeline_result)
    raw["agent_output"]["candidate_actions"][0][
        "supporting_evidence_chunk_ids"
    ] = ["MISSING_CHUNK"]
    prediction = _export(raw)
    action = prediction["prediction"]["candidate_actions"][0]
    assert action["supporting_evidence_chunk_ids"] == []
    assert prediction["diagnostics"]["invalid_support_references"] == [
        {
            "action_id": "verify_power_isolation",
            "field": "supporting_evidence_chunk_ids",
            "identifier": "MISSING_CHUNK",
        }
    ]
