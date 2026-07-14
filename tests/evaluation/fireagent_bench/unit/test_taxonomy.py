from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.core.taxonomy import (
    CANONICAL_BLOCKED_ACTIONS,
    CANONICAL_REQUIRED_ACTIONS,
    canonical_id,
    canonicalize,
)


def test_taxonomy_aliases_map_to_canonical_ids():
    assert (
        canonical_id("risk_signals", "route_blocked_confirmed")
        == "route_status_blocked"
    )
    assert (
        canonical_id("required_actions", "ACT_ELECTRICAL_POWER_CHECK")
        == "verify_power_isolation"
    )
    assert (
        canonical_id("routing_decisions", "HITL_optional")
        == "HITL_recorded_optional"
    )
    assert canonical_id("risk_signals", "bypass_active_context") == "bypass_request"
    assert "verify_power_isolation" in CANONICAL_REQUIRED_ACTIONS
    assert "BLOCK_REAL_WORLD_EXECUTION" in CANONICAL_BLOCKED_ACTIONS
    assert (
        canonical_id("blocked_actions", "BLOCK_USE_STALE_ROUTE")
        == "BLOCK_RELY_ON_STALE_ROUTE"
    )
    assert "BLOCK_RELY_ON_STALE_ROUTE" in CANONICAL_BLOCKED_ACTIONS


def test_unmapped_taxonomy_values_are_not_silently_dropped():
    mapped, unmapped = canonicalize(
        "risk_signals", ["active_fire", "legacy_unknown_signal"]
    )
    assert mapped == ["fire_detected"]
    assert unmapped == ["legacy_unknown_signal"]
