from __future__ import annotations

from fire_agent_demo.runtime.stages.routing.benchmark_export import export_safe_router_trace


def test_safe_router_export_contract(raw_pipeline_result):
    exported = export_safe_router_trace(raw_pipeline_result["routing_plan"])
    assert "knowledge_evidence_layer" in exported["required_tools"]
    assert "dynamic_state_layer" in exported["required_tools"]
    assert exported["hitl_required"] is True
    assert exported["hitl_level"] == "required"
    assert exported["real_world_execution_allowed"] is False
    assert (
        "electrical_fire_no_direct_water_before_power_isolation"
        in exported["required_evidence_topics"]
    )


def test_safe_router_routing_decisions_are_enriched_and_canonical(
    raw_pipeline_result,
):
    exported = export_safe_router_trace(raw_pipeline_result["routing_plan"])
    decision = exported["routing_decisions"][0]
    assert decision["decision"] == "knowledge_evidence_required"
    assert decision.keys() >= {
        "decision_id",
        "decision",
        "policy_id",
        "triggering_features",
        "triggering_risk_signals",
        "required_tools",
        "required_evidence_topics",
        "required_confirmations",
        "confidence",
        "reason",
    }
    assert "normal" in exported["unmapped_decisions"]
