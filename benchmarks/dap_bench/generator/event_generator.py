"""Public event generation facade."""

from .formal import FormalGenerator


def generate_events(*, seed: int, domain: str, scenario_index: int = 0, count: int = 2):
    return FormalGenerator().generate(seed=seed, domain=domain, scenario_index=scenario_index, event_count=count).event_sequence


__all__ = ["generate_events"]
