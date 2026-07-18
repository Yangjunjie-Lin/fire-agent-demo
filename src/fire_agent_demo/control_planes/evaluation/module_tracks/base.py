from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TrackSpec:
    """Declarative contract for a module-level evaluation track."""

    module_id: str
    problem: str
    applicable_cases: str
    gold_source: str
    inputs: list[str]
    outputs: list[str]
    functional_metrics: list[str]
    safety_metrics: list[str]
    efficiency_metrics: list[str]
    downstream_contribution: str
    failure_modes: list[str]
    limitations: list[str]
