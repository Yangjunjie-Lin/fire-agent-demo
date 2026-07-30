"""Frozen deterministic seed schedule."""

BASE_SEED = 10_031


def trajectory_seed(domain_index: int, scenario_index: int, trajectory_index: int) -> int:
    return BASE_SEED + domain_index * 100_000 + scenario_index * 100 + trajectory_index


__all__ = ["BASE_SEED", "trajectory_seed"]
