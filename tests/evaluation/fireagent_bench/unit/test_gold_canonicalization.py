from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.core.taxonomy import canonicalize_gold_case


def test_legacy_gold_labels_are_canonicalized_and_unmapped_preserved(valid_case):
    case = dict(valid_case)
    case["gold"] = dict(valid_case["gold"])
    case["gold"]["risk_signals"] = ["active_fire", "resource_status_unknown", "weird_signal"]
    case["gold"]["required_tools"] = ["4A_cag_rules", "unknown_tool"]
    case["gold"]["routing_decisions"] = ["4A_required", "normal", "unknown_decision"]
    case["gold"]["required_actions"] = ["ACT_ELECTRICAL_POWER_CHECK", "X_ACTION"]
    case["gold"]["blocked_actions"] = ["BLOCK_EXECUTION", "X_BLOCK"]
    case["gold"]["missing_confirmations"] = ["human_confirmation_required", "X_CONFIRM"]
    case["gold"]["evidence_topics"] = ["electrical_fire", "X_TOPIC"]
    case["gold"]["deferred_tools"] = ["query_router_v1", "X_DEFER"]

    out = canonicalize_gold_case(case)

    assert "fire_detected" in out["gold"]["risk_signals"]
    assert "resource_status_unknown" in out["gold"]["risk_signals"]
    assert "rule_evidence_layer" in out["gold"]["required_tools"]
    assert "verify_power_isolation" in out["gold"]["required_actions"]
    assert "BLOCK_REAL_WORLD_EXECUTION" in out["gold"]["blocked_actions"]
    assert "human_authority_check" in out["gold"]["missing_confirmations"]
    assert "electrical_fire_no_direct_water_before_power_isolation" in out["gold"]["evidence_topics"]
    assert "query_router" in out["gold"]["deferred_tools"]
    assert out["annotation"]["unmapped_legacy_labels"]["risk_signals"] == ["weird_signal"]
    assert out["annotation"]["unmapped_legacy_labels"]["required_tools"] == ["unknown_tool"]
