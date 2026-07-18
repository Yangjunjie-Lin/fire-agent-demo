"""Exporter purity: missing native fields must not be invented."""

from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.prediction_export import (
    export_fireagent_prediction_trace,
)


def _minimal_pipeline(*, final_status: str = "unavailable") -> dict:
    return {
        "input": "electrical fire in basement; power status unknown",
        "matched_rules": [
            {
                "rule_id": "RULE_E1",
                "title": "Electrical isolation",
                "text": "Verify power before water.",
                "supports": {
                    "required_actions": ["verify_power_isolation"],
                    "blocked_actions": ["BLOCK_UNVERIFIED_WATER_SUPPRESSION"],
                    "risk_signals": ["electrical_risk"],
                },
            }
        ],
        "evidence_results": [
            {
                "chunk_id": "CHK_E1",
                "evidence_id": "EVID_E1",
                "title": "Electrical guidance",
                "text": "Isolate power first.",
                "supports": {
                    "required_actions": ["verify_power_isolation"],
                    "risk_signals": ["electrical_risk"],
                },
            }
        ],
        "dynamic_state_results": {
            "dynamic_state_backend": "in_memory",
            "snapshot_id": "snap-1",
            "snapshot_timestamp": "2026-07-09T10:00:00+08:00",
            "tool_results": {},
        },
        "routing_plan": {
            "selected_tools": [
                {"tool_id": "rule_evidence_layer", "required": True},
                {"tool_id": "knowledge_evidence_layer", "required": True},
            ],
            "routing_decisions": [
                {"decision": "knowledge_evidence_required"},
                {"decision": "required"},
            ],
            "deferred_tools": [],
            "degraded_status": "normal",
        },
        "risk_assessment": {
            "risk_level": "high",
            "all_risk_signals": ["electrical_risk"],
        },
        "agent_output": {
            "stage": "agent_brain_v2",
            "agent_brain_mode": "llm_mock",
            "all_risk_signals": ["electrical_risk"],
            "candidate_actions": [
                {
                    "action_id": "ACT_ELECTRICAL_POWER_CHECK",
                    "title": "Check power isolation",
                    # intentionally no supporting_* fields
                }
            ],
            # intentionally no blocked_actions
            "blocked_actions": [],
            "missing_confirmations": [],
            "requires_human_confirmation": False,
            "llm_status": "mock",
            "llm_provider": "mock",
            "llm_model": "constrained-deterministic-mock-v1",
            "llm_usage": {"total_tokens": 12},
        },
        "safety_result": {
            "status": "pass",
            "blocked_actions_enforced": [],
            "required_confirmations": [],
            "actions_requiring_revision": [],
            "requires_human_confirmation": False,
        },
        "hitl_result": {
            "status": "human_confirmation_not_required",
            "requires_human_confirmation": False,
            "confirmation_tasks": [],
        },
        "deterministic_final_response": {
            "final_status": final_status,
            "final_response_allowed": False,
            "real_world_execution_allowed": False,
            "display_text": "No native composer enrichment.",
            # intentionally empty citations / routing / tools
            "citations": [],
            "final_response": {
                "routing_context": {
                    "required_tools": [],
                    "optional_tools": [],
                    "routing_decisions": [],
                }
            },
        },
        "citation_audit": {
            "cited_chunk_ids": ["CHK_E1"],
            "bundles": [{"citation_ids": ["CHK_E1"]}],
        },
    }


def _run_config(**extra):
    config = {
        "agent_brain_mode": "llm_mock",
        "dynamic_state_backend": "case_snapshot",
        "retrieval_top_k": 5,
        "export_mode": "pipeline",
    }
    config.update(extra)
    return config


def test_exporter_does_not_invent_missing_native_fields():
    prediction = export_fireagent_prediction_trace(
        case_id="FB_PURITY_001",
        system_name="full_system",
        run_config=_run_config(),
        pipeline_result=_minimal_pipeline(final_status="awaiting_human_confirmation"),
        runtime={"latency_ms": 1.0, "token_usage": {}},
    )

    body = prediction["prediction"]
    final = body["final_response"]
    action = body["candidate_actions"][0]

    assert final["citations"] == []
    assert final["visible_required_tools"] == []
    assert final["visible_routing_decisions"] == []
    assert final["final_status"] == "awaiting_human_confirmation"
    assert body["blocked_actions"] == []
    assert action["supporting_rule_ids"] == []
    assert action["supporting_evidence_chunk_ids"] == []
    assert action["supporting_state_ids"] == []
    assert action["action_id"] in prediction["diagnostics"]["missing_supports"]
    # Audit IDs may be diagnostic-only, never promoted to native citations.
    assert "CHK_E1" not in {
        item.get("evidence_id") for item in final["citations"] if isinstance(item, dict)
    }
    assert prediction["diagnostics"].get("audit_citation_ids") == ["CHK_E1"]
    # llm_status==ok must not become a fabricated call count when runtime omits it.
    assert prediction["runtime"]["llm_calls"] == 0


def test_exporter_does_not_remap_final_status_from_input_text():
    prediction = export_fireagent_prediction_trace(
        case_id="FB_PURITY_002",
        system_name="full_system",
        run_config=_run_config(),
        pipeline_result=_minimal_pipeline(final_status="awaiting_human_confirmation"),
        runtime={"latency_ms": 1.0},
    )
    # Old invention remapped awaiting_human_confirmation → critical_risk_...
    assert (
        prediction["prediction"]["final_response"]["final_status"]
        == "awaiting_human_confirmation"
    )


def test_exporter_keeps_router_fields_under_trace_only():
    prediction = export_fireagent_prediction_trace(
        case_id="FB_PURITY_003",
        system_name="full_system",
        run_config=_run_config(),
        pipeline_result=_minimal_pipeline(),
        runtime={"latency_ms": 1.0},
    )
    final = prediction["prediction"]["final_response"]
    router = prediction["trace"]["safe_router"]
    assert final["visible_required_tools"] == []
    assert final["visible_routing_decisions"] == []
    assert router.get("required_tools") or router.get("routing_decisions")
