from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.taxonomy import canonical_id


def test_legacy_tool_ids_map_to_engineering_module_names():
    assert canonical_id("tools", "4A_rule_filter") == "rule_evidence_layer"
    assert canonical_id("tools", "4B_evidence_grounding") == "knowledge_evidence_layer"
    assert canonical_id("tools", "4C_dynamic_state_tools") == "dynamic_state_layer"


def test_legacy_routing_decisions_map_to_engineering_names():
    assert canonical_id("routing_decisions", "4B_required") == "knowledge_evidence_required"
    assert canonical_id("routing_decisions", "4C_required") == "dynamic_state_required"
