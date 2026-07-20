from datetime import datetime, timezone

import fire_agent_demo.runtime.stages.context.state.runtime_state as dynamic_state
from fire_agent_demo.runtime.stages.context.state.runtime_state import InMemoryObservationStore, adapt_snapshot_to_observations, materialize_current_state
from fire_agent_demo.runtime.stages.context.tools.tool_runner import run_tools


def test_dynamic_state_exports_preserve_database_and_temporal_names():
    assert "get_latest_state" in dynamic_state.__all__
    assert "adapt_snapshot_to_observations" in dynamic_state.__all__


def test_legacy_snapshot_materializes_and_rejected_observation_is_ignored():
    snapshot = {"snapshot_id": "S", "timestamp": "2026-01-01T00:00:00+00:00", "routes": {"route_1": {"status": "open", "confidence": 0.8, "ttl_seconds": 600, "source": "simulation"}}}
    observations = adapt_snapshot_to_observations(snapshot, now=datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert observations[0]["observation_id"].startswith("OBS_")
    store = InMemoryObservationStore(); store.append(observations[0])
    rejected = {**observations[0], "observation_id": "OBS_REJECTED", "state_id": "STATE_REJECTED", "status": "blocked", "review_status": "rejected", "observed_at": "2026-01-01T00:01:00+00:00"}
    store.append(rejected)
    current = materialize_current_state(store, now=datetime(2026, 1, 1, 0, 2, tzinfo=timezone.utc))
    assert current["route_1"]["status"] == "open"


def test_tool_runner_executes_high_risk_multi_source_reconciliation():
    base = {
        "entity_id": "route_1", "entity_type": "route",
        "observed_at": "2026-01-01T00:00:00+00:00", "received_at": "2026-01-01T00:00:01+00:00",
        "source_type": "simulation", "source_reliability": 0.8, "confidence": 0.8,
        "ttl_seconds": 999999999, "review_status": "verified", "conflicts_with": [],
    }
    snapshot = {"snapshot_id": "CONFLICT", "observations": [
        {**base, "state_id": "STATE_OPEN", "observation_id": "OBS_OPEN", "source": "sensor_a", "status": "open"},
        {**base, "state_id": "STATE_BLOCKED", "observation_id": "OBS_BLOCKED", "source": "sensor_b", "status": "blocked"},
    ]}
    result = run_tools({"tool_queries": ["get_route_status"]}, dynamic_state=snapshot, now=datetime(2026, 1, 1, 0, 1, tzinfo=timezone.utc))
    assert result["state_reconciliation"][0]["resolution_status"] == "unresolved"
    assert result["materialized_current_state"]["route_1"]["unresolved_conflict"] is True
    assert result["requires_human_confirmation"] is True
