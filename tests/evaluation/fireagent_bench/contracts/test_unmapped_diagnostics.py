from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.execution.prediction_export import export_fireagent_prediction_trace


def test_ignored_legacy_metadata_does_not_pollute_unmapped(raw_pipeline_result):
    raw_pipeline_result["supervisor_plan"]["incident_features"]["human_confirmation_required"] = True
    out = export_fireagent_prediction_trace(
        case_id="FB_UNMAPPED_TEST",
        system_name="full_system",
        run_config={
            "llm_mode": "mock",
            "input_llm_mode": "mock",
            "agent_brain_llm_mode": "mock_api",
            "dynamic_state_backend": "case_snapshot",
            "retrieval_top_k": 5,
        },
        pipeline_result=raw_pipeline_result,
        runtime={"latency_ms": 1, "llm_calls": 0, "token_usage": {}},
    )
    assert "normal" not in out["diagnostics"]["unmapped_fields"].get("safe_router.unmapped_decisions", [])
    assert out["diagnostics"]["ignored_legacy_metadata"]["safe_router.unmapped_decisions"][0]["value"] == "normal"
    assert "prediction.risk_signals" not in out["diagnostics"]["unmapped_fields"] or "human_confirmation_required" not in out["diagnostics"]["unmapped_fields"].get("prediction.risk_signals", [])
