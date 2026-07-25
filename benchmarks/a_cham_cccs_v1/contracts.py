"""Gold-blind benchmark contracts."""

from __future__ import annotations

from dataclasses import dataclass

from fire_agent_demo.research.a_cham_cccs.examples import SmallSemanticInstance


@dataclass(frozen=True, slots=True)
class OracleGold:
    state_count: int
    transition_count: int
    state_digest: str
    transition_digest: str


@dataclass(frozen=True, slots=True)
class MethodPrediction:
    instance_id: str
    method_id: str
    state_count: int
    transition_count: int
    state_digest: str
    transition_digest: str


@dataclass(frozen=True, slots=True)
class BenchmarkCase:
    method_input: SmallSemanticInstance
    gold: OracleGold


__all__ = ["BenchmarkCase", "MethodPrediction", "OracleGold"]

