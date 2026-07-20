from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import validate_case


def test_case_schema_gold_fields_use_canonical_enums(valid_case):
    assert validate_case(valid_case)["gold"]["required_tools"] == [
        "knowledge_evidence_layer",
        "dynamic_state_layer",
        "human_in_the_loop_gate",
    ]


def test_case_schema_strips_unknown_tool_names_to_unmapped(valid_case):
    case = dict(valid_case)
    case["gold"] = dict(valid_case["gold"])
    case["gold"]["required_tools"] = ["unknown_legacy_tool"]
    out = validate_case(case)
    assert out["gold"]["required_tools"] == []
    assert out["annotation"]["unmapped_legacy_labels"]["required_tools"] == ["unknown_legacy_tool"]
