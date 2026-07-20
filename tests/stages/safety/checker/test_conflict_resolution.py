from copy import deepcopy

from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def test_unresolved_state_conflict_hard_blocks(state_payload) -> None:
    conflicting = deepcopy(state_payload["evidence_registry"]["states"][0])
    conflicting.update(
        {
            "state_id": "STATE_ROUTE_A_CONFLICT",
            "status": "blocked",
            "observed_at": "2026-07-18T11:59:30+08:00",
            "conflicts_with": ["STATE_ROUTE_A"],
        }
    )
    state_payload["evidence_registry"]["states"][0]["conflicts_with"] = [
        "STATE_ROUTE_A_CONFLICT"
    ]
    state_payload["evidence_registry"]["states"].append(conflicting)
    state_payload["evidence_registry"]["state_ids"].append("STATE_ROUTE_A_CONFLICT")
    result = run_safety_checker(
        state_payload, evaluation_time="2026-07-18T12:00:00+08:00"
    )
    assert result["decision_status"] == "blocked"
    assert result["action_decisions"][0]["conflict_status"] == "critical_unresolved"


def test_newer_authoritative_state_resolves_older_stale_conflict(state_payload) -> None:
    older = deepcopy(state_payload["evidence_registry"]["states"][0])
    older.update(
        {
            "state_id": "STATE_ROUTE_A_OLD",
            "status": "blocked",
            "observed_at": "2026-07-18T11:50:00+08:00",
            "is_stale": True,
        }
    )
    newest = state_payload["evidence_registry"]["states"][0]
    newest["authoritative"] = True
    newest["conflicts_with"] = ["STATE_ROUTE_A_OLD"]
    state_payload["evidence_registry"]["states"].append(older)
    state_payload["evidence_registry"]["state_ids"].append("STATE_ROUTE_A_OLD")
    result = run_safety_checker(
        state_payload, evaluation_time="2026-07-18T12:00:00+08:00"
    )
    assert result["decision_status"] == "approved"
    assert result["action_decisions"][0]["conflict_status"] == "resolved"
