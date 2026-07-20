from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.prediction_export import export_fireagent_prediction_trace


def test_location_and_grounded_markers_are_ignored_metadata(raw_pipeline_result):
    raw_pipeline_result["routing_plan"]["evidence_requirements"]["missing_information"] = [
        "location",
        "grounded_rule_or_evidence_matches",
    ]
    out = export_fireagent_prediction_trace(
        case_id="FB_LEGACY_META",
        system_name="full_system",
        run_config={
            "agent_brain_mode": "llm_mock",
            "dynamic_state_backend": "case_snapshot",
            "retrieval_top_k": 5,
        },
        pipeline_result=raw_pipeline_result,
        runtime={"latency_ms": 1, "llm_calls": 0, "token_usage": {}},
    )
    assert "location" not in out["diagnostics"]["unmapped_fields"].get("safe_router.unmapped_confirmations", [])
    assert "grounded_rule_or_evidence_matches" not in out["diagnostics"]["unmapped_fields"].get(
        "safe_router.unmapped_confirmations", []
    )
    ignored = out["diagnostics"]["ignored_legacy_metadata"]["safe_router.unmapped_confirmations"]
    reasons = {item["reason"] for item in ignored}
    assert "location_missing_info_not_canonical_confirmation" in reasons
    if any(item["value"] == "grounded_rule_or_evidence_matches" for item in ignored):
        assert "legacy_evidence_gap_marker_not_canonical_confirmation" in reasons
