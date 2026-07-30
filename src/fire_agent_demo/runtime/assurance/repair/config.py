"""Frozen deterministic solver configurations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from ..contracts.common import stable_hash
from .contracts import MARPCostConfig, default_cost_config


EXACT_SOLVER_NAME = "a_cham_marp_cp_sat_oracle"
EXACT_SOLVER_VERSION = "1.0.0"
SCALABLE_SOLVER_NAME = "a_cham_marp_bounded_beam"
SCALABLE_SOLVER_VERSION = "1.0.0"


@dataclass(frozen=True, slots=True)
class ExactSolverConfig:
    time_limit_seconds: float = 10.0
    random_seed: int = 0
    num_workers: int = 1
    log_search_progress: bool = False
    max_positions_extra: int = 2
    schema_version: str = "a-cham-marp-exact-config-v1"

    def config_hash(self) -> str:
        return stable_hash(asdict(self))


@dataclass(frozen=True, slots=True)
class ScalableSolverConfig:
    beam_width: int = 8
    max_depth: int = 8
    max_candidates: int = 64
    time_limit_seconds: float = 2.0
    llm_enabled: bool = False
    schema_version: str = "a-cham-marp-scalable-config-v1"

    def config_hash(self) -> str:
        return stable_hash(asdict(self))


@dataclass(frozen=True, slots=True)
class MARPConfig:
    cost: MARPCostConfig = default_cost_config()
    exact: ExactSolverConfig = ExactSolverConfig()
    scalable: ScalableSolverConfig = ScalableSolverConfig()
    schema_version: str = "a-cham-marp-config-v1"

    def config_hash(self) -> str:
        return stable_hash(
            {
                "schema_version": self.schema_version,
                "cost": self.cost.to_dict(),
                "exact": asdict(self.exact),
                "scalable": asdict(self.scalable),
            }
        )


__all__ = [
    "EXACT_SOLVER_NAME",
    "EXACT_SOLVER_VERSION",
    "MARPConfig",
    "SCALABLE_SOLVER_NAME",
    "SCALABLE_SOLVER_VERSION",
    "ExactSolverConfig",
    "ScalableSolverConfig",
]
