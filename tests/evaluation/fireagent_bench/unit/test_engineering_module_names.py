from __future__ import annotations

from fire_agent_demo.shared.identifiers.taxonomy import canonical_id
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.trace_layers import (
    LEGACY_TRACE_ALIASES,
    get_trace_layer,
)


def test_legacy_tool_ids_map_to_engineering_module_names():
    assert canonical_id("tools", "4A_rule_filter") == "rule_evidence_layer"
    assert canonical_id("tools", "4B_evidence_grounding") == "knowledge_evidence_layer"
    assert canonical_id("tools", "4C_dynamic_state_tools") == "dynamic_state_layer"


def test_legacy_routing_decisions_map_to_engineering_names():
    assert canonical_id("routing_decisions", "4B_required") == "knowledge_evidence_required"
    assert canonical_id("routing_decisions", "4C_required") == "dynamic_state_required"


def test_trace_layer_helper_reads_canonical_and_legacy_keys():
    canonical_trace = {
        "rule_evidence_layer": {"matches": [{"rule_id": "R1"}]},
        "knowledge_evidence_layer": {"results": [{"evidence_id": "E1"}]},
        "dynamic_state_layer": {"states": [{"state_id": "S1"}]},
    }
    assert get_trace_layer(canonical_trace, "rule_evidence_layer")["matches"][0][
        "rule_id"
    ] == "R1"

    legacy_trace = {
        "rule_filter_4a": {"matches": [{"rule_id": "R2"}]},
        "evidence_4b": {"results": [{"evidence_id": "E2"}]},
        "dynamic_state_4c": {"states": [{"state_id": "S2"}]},
    }
    assert get_trace_layer(legacy_trace, "rule_evidence_layer")["matches"][0][
        "rule_id"
    ] == "R2"
    assert LEGACY_TRACE_ALIASES["evidence_4b"] == "knowledge_evidence_layer"
