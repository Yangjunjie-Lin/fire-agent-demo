"""Frozen configuration contract for the DAP-Bench formal generator."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

GENERATOR_VERSION = "dap-formal-generator-1.0.0"


@dataclass(frozen=True, slots=True)
class GeneratorConfig:
    node_count: int = 12
    action_count: int = 4
    plan_step_count: int = 4
    dependency_count: int = 8
    and_ratio: float = 0.35
    or_ratio: float = 0.25
    not_ratio: float = 0.15
    threshold_ratio: float = 0.25
    critical_dependency_ratio: float = 0.4
    hard_blocker_ratio: float = 0.15
    alternative_path_count: int = 2
    plan_branching_factor: int = 2
    dependency_depth: int = 3
    certificate_count: int = 4
    event_count: int = 2
    event_locality: float = 0.65
    event_severity: float = 0.55
    affected_region_count: int = 1
    state_conflict_probability: float = 0.12
    state_expiry_probability: float = 0.12
    resource_version_change_probability: float = 0.12
    repair_feasibility: float = 0.8

    def __post_init__(self) -> None:
        for name in (
            "node_count",
            "action_count",
            "plan_step_count",
            "dependency_count",
            "alternative_path_count",
            "plan_branching_factor",
            "dependency_depth",
            "certificate_count",
            "event_count",
            "affected_region_count",
        ):
            if int(getattr(self, name)) <= 0:
                raise ValueError(f"{name} must be positive")
        for name in (
            "and_ratio",
            "or_ratio",
            "not_ratio",
            "threshold_ratio",
            "critical_dependency_ratio",
            "hard_blocker_ratio",
            "event_locality",
            "event_severity",
            "state_conflict_probability",
            "state_expiry_probability",
            "resource_version_change_probability",
            "repair_feasibility",
        ):
            if not 0.0 <= float(getattr(self, name)) <= 1.0:
                raise ValueError(f"{name} must be in [0,1]")
        ratio_total = self.and_ratio + self.or_ratio + self.not_ratio + self.threshold_ratio
        if abs(ratio_total - 1.0) > 1e-9:
            raise ValueError("logical operator ratios must sum to 1")
        if self.certificate_count < self.action_count:
            raise ValueError("certificate_count must cover every action")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
