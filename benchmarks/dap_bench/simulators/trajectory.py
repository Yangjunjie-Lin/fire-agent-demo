"""Deterministic event-sequence simulator.

Simulation is a data source, not a safety authority.  It records snapshots and
deltas so that every trajectory can be replayed from its initial state.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from ..contracts import Event, stable_hash
from ..generator.formal import FormalGenerator


@dataclass(frozen=True, slots=True)
class SimulationScenario:
    scenario_id: str
    domain: str
    initial_state: dict[str, Any]
    initial_plan: tuple[dict[str, Any], ...]
    initial_dependencies: tuple[dict[str, Any], ...]
    initial_certificates: tuple[dict[str, Any], ...]
    events: tuple[Event, ...]
    snapshots: tuple[dict[str, Any], ...]
    deltas: tuple[dict[str, Any], ...]
    expected_lifecycle_transitions: tuple[str, ...]
    seed: int
    simulator_version: str = "dap-state-simulator-1.0.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "domain": self.domain,
            "initial_state": self.initial_state,
            "initial_plan": list(self.initial_plan),
            "initial_dependencies": list(self.initial_dependencies),
            "initial_certificates": list(self.initial_certificates),
            "events": [item.to_dict() for item in self.events],
            "snapshots": list(self.snapshots),
            "deltas": list(self.deltas),
            "expected_lifecycle_transitions": list(self.expected_lifecycle_transitions),
            "seed": self.seed,
            "simulator_version": self.simulator_version,
            "checksum": stable_hash({
                "scenario_id": self.scenario_id,
                "events": [item.to_dict() for item in self.events],
                "snapshots": self.snapshots,
                "deltas": self.deltas,
            }),
        }


def build_simulation_scenario(
    *, seed: int, domain: str, scenario_index: int, event_count: int = 8
) -> SimulationScenario:
    instance = FormalGenerator().generate(
        seed=seed,
        domain=domain,
        scenario_index=scenario_index,
        trajectory_index=0,
        source_layer="SIMULATION",
        split="train",
        event_count=max(1, event_count),
    )
    events = list(instance.event_sequence)
    # Ensure every simulation scenario can exercise duplicate/out-of-order and
    # delayed events without changing the semantic event vocabulary.
    if scenario_index % 6 == 0 and events:
        duplicate = replace(events[0], event_id=f"{events[0].event_id}-DUP", duplicate_of=events[0].event_id, sequence_index=len(events))
        events.append(duplicate)
    if scenario_index % 7 == 0 and len(events) > 2:
        events[1], events[2] = replace(events[2], sequence_index=1, delayed=True), replace(events[1], sequence_index=2, delayed=True)
    state = dict(instance.initial_snapshot)
    snapshots = [dict(state)]
    deltas: list[dict[str, Any]] = []
    for event in events:
        delta: dict[str, Any] = {"timestamp": event.timestamp, "event_id": event.event_id}
        if event.event_type in {"STATE_EXPIRED", "SENSOR_CONFLICT", "EVIDENCE_CONTRADICTED", "HARD_BLOCK_ACTIVATED"}:
            delta["repair_feasible"] = False if event.event_type == "HARD_BLOCK_ACTIVATED" else state.get("repair_feasible", True)
        if event.event_type == "RULE_SUPERSEDED":
            delta["rule_version"] = event.attributes.get("rule_version")
        if event.event_type == "RESOURCE_VERSION_CHANGED":
            delta["resource_version"] = f"resource-v{event.sequence_index + 2}"
        state_update = {key: value for key, value in delta.items() if key != "event_id"}
        state.update(state_update)
        deltas.append(delta)
        snapshots.append(dict(state))
    transitions = tuple(
        "BLOCKED" if event.event_type == "HARD_BLOCK_ACTIVATED" else "REVERIFY" if event.event_type in {"STATE_EXPIRED", "CONFIRMATION_EXPIRED", "RULE_SUPERSEDED"} else "IMPACT_ASSESSMENT"
        for event in events
    )
    return SimulationScenario(
        scenario_id=f"SIM-{domain[:2].upper()}-{scenario_index:04d}",
        domain=domain,
        initial_state=dict(instance.initial_snapshot),
        initial_plan=tuple(instance.initial_actah.get("nodes", ())),
        initial_dependencies=instance.initial_dependencies,
        initial_certificates=instance.initial_certificates,
        events=tuple(events),
        snapshots=tuple(snapshots),
        deltas=tuple(deltas),
        expected_lifecycle_transitions=transitions,
        seed=seed,
    )


def replay_scenario(scenario: SimulationScenario) -> tuple[dict[str, Any], ...]:
    state = dict(scenario.initial_state)
    snapshots = [dict(state)]
    for delta in scenario.deltas:
        state.update({key: value for key, value in delta.items() if key not in {"event_id"}})
        snapshots.append(dict(state))
    return tuple(snapshots)


__all__ = ["SimulationScenario", "build_simulation_scenario", "replay_scenario"]
