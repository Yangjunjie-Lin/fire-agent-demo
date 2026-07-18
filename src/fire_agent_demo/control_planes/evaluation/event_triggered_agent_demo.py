"""External evaluation orchestration for event-triggered pipeline scenarios."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.context.state.events.threshold_event_simulation import (
    build_behavior_payload_from_snapshot,
    run_threshold_event_simulation,
)
from fire_agent_demo.runtime.stages.decision.agent_brain.service import run_agent_brain
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def run_event_triggered_agent_demo(
    snapshots: list[dict[str, Any]],
    *,
    raw_input: str | None = None,
) -> dict[str, Any]:
    """Run the legacy evaluation scenario without adding downstream runtime imports."""

    simulation_result = run_threshold_event_simulation(snapshots)
    latest_snapshot = _as_dict(simulation_result.get("latest_snapshot"))
    latest_event_candidates = _as_list(
        simulation_result.get("latest_event_candidates")
    )
    behavior_payload = build_behavior_payload_from_snapshot(
        snapshot=latest_snapshot,
        event_candidates=latest_event_candidates,
        raw_input=raw_input,
    )
    agent_brain = run_agent_brain(behavior_payload)
    safety_checker = run_safety_checker(agent_brain)
    return {
        "stage": "threshold_event_triggered_agent_demo_v1",
        "mode": "event_candidates_to_agent_brain_and_safety_checker",
        "event_simulation": simulation_result,
        "behavior_payload": behavior_payload,
        "agent_brain": agent_brain,
        "safety_checker": safety_checker,
    }


__all__ = ["run_event_triggered_agent_demo"]
