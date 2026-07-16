"""Configuration models for Evidence-State Constrained Planning."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ESPCConfig:
    schema_version: str = "espc-config-v1"
    max_candidate_plans: int = 3
    max_planning_depth: int = 6
    revision_limit: int = 1
    minimum_support_score: float = 0.25
    minimum_critical_support_score: float = 0.5
    real_world_execution_allowed: bool = False

    def __post_init__(self) -> None:
        if not 1 <= self.max_candidate_plans <= 3:
            raise ValueError("max_candidate_plans must be in [1,3]")
        if not 1 <= self.max_planning_depth <= 12:
            raise ValueError("max_planning_depth must be in [1,12]")
        if not 0 <= self.revision_limit <= 1:
            raise ValueError("revision_limit must be in [0,1]")
        if self.real_world_execution_allowed:
            raise ValueError("real_world_execution_allowed must remain false")
