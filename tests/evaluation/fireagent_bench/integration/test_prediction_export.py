from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.prediction_export import (
    export_fireagent_prediction_trace,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import validate_prediction


def _export(raw_pipeline_result):
    return export_fireagent_prediction_trace(
        case_id="FB_EXPORT_TEST",
        system_name="full_system",
        run_config={
            "agent_brain_mode": "llm_mock",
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
    assert "legacy_trace_aliases" not in prediction["trace"]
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


def test_prediction_trace_separates_authoritative_facts_from_model_assessment(
    raw_pipeline_result,
):
    authoritative = {
        "risk_level": "high",
        "fire_type": "electrical_fire",
        "smoke_level": "high",
    }
    model_assessment = {
        "summary": "Model-assisted bounded assessment.",
        "risk_reasoning": "Audit-only reasoning.",
        "key_findings": [],
    }
    raw_pipeline_result["agent_output"]["situation_summary"] = authoritative
    raw_pipeline_result["agent_output"][
        "llm_situation_assessment"
    ] = model_assessment

    prediction = _export(raw_pipeline_result)
    agent_trace = prediction["trace"]["agent_brain"]

    assert agent_trace["authoritative_situation_summary"] == authoritative
    assert agent_trace["llm_situation_assessment"] == model_assessment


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
