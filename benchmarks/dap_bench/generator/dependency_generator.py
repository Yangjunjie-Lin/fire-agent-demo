"""Public dependency generation facade with no runtime imports."""

from .formal import FormalGenerator


def generate_dependencies(*, seed: int, domain: str, scenario_index: int = 0) -> tuple[dict, ...]:
    return FormalGenerator().generate(seed=seed, domain=domain, scenario_index=scenario_index).initial_dependencies


__all__ = ["generate_dependencies"]
