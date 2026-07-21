"""Public plan generation facade."""

from .formal import FormalGenerator


def generate_plan(*, seed: int, domain: str, scenario_index: int = 0) -> tuple[dict, ...]:
    return tuple(FormalGenerator().generate(seed=seed, domain=domain, scenario_index=scenario_index).initial_actah.get("nodes", ()))


__all__ = ["generate_plan"]
