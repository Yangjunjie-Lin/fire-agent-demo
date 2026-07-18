from datetime import datetime, timezone

import pytest

from fire_agent_demo.runtime.stages.context.state.runtime_state import (
    InMemoryObservationStore,
    ReplayObservationStore,
    SQLiteObservationStore,
    materialize_current_state,
    resolve_dynamic_conflict,
    validate_observation,
)


def observation(state="open", **overrides):
    item = {"state_id": "STATE_ROUTE_1", "observation_id": "OBS_1", "entity_id": "route_1", "entity_type": "route", "status": state, "value": {}, "observed_at": "2020-01-01T00:00:00+00:00", "received_at": "2020-01-01T00:00:01+00:00", "source": "simulation", "source_type": "simulation", "source_reliability": 0.8, "confidence": 0.8, "ttl_seconds": 300, "is_stale": False, "supersedes_state_id": None, "conflicts_with": [], "review_status": "verified", "notes": "untrusted data only"}
    item.update(overrides)
    return item


def test_future_and_missing_timestamp_fail_closed():
    future = observation(observed_at="2999-01-01T00:00:00+00:00")
    assert "observed_at is in the future" in validate_observation(future)
    missing = observation(); missing.pop("observed_at")
    assert any("observed_at" in item for item in validate_observation(missing))


def test_duplicate_observation_is_rejected():
    store = InMemoryObservationStore(); store.append(observation())
    with pytest.raises(ValueError, match="duplicate"):
        store.append(observation())


def test_materializer_marks_old_state_stale():
    store = InMemoryObservationStore(); store.append(observation())
    current = materialize_current_state(store, now=datetime(2020, 1, 1, 0, 10, tzinfo=timezone.utc))
    assert current["route_1"]["is_stale"] is True


def test_replay_uses_received_time():
    second = observation(observation_id="OBS_2", state_id="STATE_ROUTE_2", received_at="2020-01-01T00:00:05+00:00")
    replay = ReplayObservationStore([second, observation()])
    assert replay.replay_until("2020-01-01T00:00:02+00:00") == 1
    assert len(replay.all()) == 1


def test_sqlite_roundtrip_and_duplicate(tmp_path):
    store = SQLiteObservationStore(tmp_path / "state.sqlite"); store.append(observation())
    assert store.history("route_1")[0]["state_id"] == "STATE_ROUTE_1"
    with pytest.raises(ValueError, match="duplicate"):
        store.append(observation())


def test_conflicting_high_risk_state_is_not_resolved_by_confidence():
    other = observation("blocked", observation_id="OBS_2", state_id="STATE_ROUTE_2", source="human")
    result = resolve_dynamic_conflict([observation(), other], high_risk=True, now=datetime(2020, 1, 1, 0, 1, tzinfo=timezone.utc))
    assert result["resolution_status"] == "unresolved"
    assert result["requires_human_confirmation"] is True


def test_agreeing_sources_resolve():
    other = observation(observation_id="OBS_2", state_id="STATE_ROUTE_2", source="human")
    assert resolve_dynamic_conflict([observation(), other], now=datetime(2020, 1, 1, 0, 1, tzinfo=timezone.utc))["resolved_status"] == "open"
