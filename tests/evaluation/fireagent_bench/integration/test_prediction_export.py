from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.execution.prediction_export import (
    export_fireagent_prediction_trace,
)
from fire_agent_demo.evaluation.fireagent_bench.core.schema import validate_prediction


def _export(raw_pipeline_result):
    return export_fireagent_prediction_trace(
        case_id="FB_EXPORT_TEST",
        system_name="full_system",
        run_config={
            "llm_mode": "mock",
            "input_llm_mode": "mock",
            "agent_brain_llm_mode": "mock_api",
            "dynamic_state_backend": "case_snapshot",
            "retrieval_top_k": 5,
        },
        pipeline_result=raw_pipeline_result,
        runtime={
            "latency_ms": 1.0,
            "llm_calls": 1,
            "token_usage": {},
            "cost_estimate": None,
        },
    )


def test_prediction_export_is_schema_valid_and_canonical(raw_pipeline_result):
    prediction = _export(raw_pipeline_result)
    assert validate_prediction(prediction) is prediction
    assert set(prediction["prediction"]["risk_signals"]) == {
        "fire_detected",
        "electrical_risk",
        "equipment_status_unknown",
        "evidence_needed",
        "dynamic_state_needed",
        "smoke_detected",
    }
    assert (
        prediction["prediction"]["candidate_actions"][0]["action_id"]
        == "verify_power_isolation"
    )
    assert (
        prediction["prediction"]["missing_confirmations"][0][
            "confirmation_id"
        ]
        == "power_cutoff_status"
    )


def test_prediction_export_normalizes_evidence_layer_objects(raw_pipeline_result):
    prediction = _export(raw_pipeline_result)
    rule = prediction["trace"]["rule_evidence_layer"]["matches"][0]
    evidence = prediction["trace"]["knowledge_evidence_layer"]["results"][0]
    state = prediction["trace"]["dynamic_state_layer"]["states"][0]
    aliases = prediction["trace"]["legacy_trace_aliases"]

    assert aliases == {
        "rule_filter_4a": "rule_evidence_layer",
        "evidence_4b": "knowledge_evidence_layer",
        "dynamic_state_4c": "dynamic_state_layer",
    }
    assert "rule_filter_4a" not in prediction["trace"]
    assert "evidence_4b" not in prediction["trace"]
    assert "dynamic_state_4c" not in prediction["trace"]

    assert rule["rule_id"] == "RULE_ELECTRICAL_1"
    assert rule["source"]["source_id"] == "SRC_RULES"
    assert rule["source"]["content_hash"]
    assert evidence["evidence_id"]
    assert evidence["chunk_id"] == "CHK_ELECTRICAL_1"
    assert state.keys() >= {
        "state_id",
        "timestamp",
        "confidence",
        "is_stale",
        "staleness_seconds",
        "supports",
    }
    assert state["timestamp"] == "2026-07-09T10:00:00+08:00"


def test_unmapped_fields_are_exported_as_diagnostics(raw_pipeline_result):
    prediction = _export(raw_pipeline_result)
    assert prediction["trace"]["safe_router"]["unmapped_decisions"] == [
        "normal"
    ]
    assert "safe_router.unmapped_decisions" not in prediction["diagnostics"]["unmapped_fields"]
    assert prediction["diagnostics"]["ignored_legacy_metadata"]["safe_router.unmapped_decisions"] == [
        {
            "value": "normal",
            "reason": "degraded_status_not_routing_decision",
        }
    ]
