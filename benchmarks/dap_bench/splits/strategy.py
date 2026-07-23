"""Scenario-grouped deterministic split strategy."""

from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from ..contracts import DAPBenchInstance


def assign_split(scenario_index: int) -> str:
    """Assign all trajectories of one base scenario to the same split.

    The 100-scenario frozen schedule reserves exactly 20% for hidden final and
    avoids scenario or trajectory leakage by construction.
    """
    value = scenario_index % 100
    if value < 35:
        return "train"
    if value < 45:
        return "development"
    if value < 55:
        return "unseen_topology_test"
    if value < 65:
        return "unseen_event_combination_test"
    if value < 72:
        return "unseen_rule_version_test"
    if value < 80:
        return "cross_domain_test"
    return "hidden_final_test"


def split_instances(instances: Iterable[DAPBenchInstance]) -> dict[str, tuple[DAPBenchInstance, ...]]:
    result: dict[str, list[DAPBenchInstance]] = defaultdict(list)
    for instance in instances:
        result[instance.split].append(instance)
    return {key: tuple(sorted(values, key=lambda item: item.instance_id)) for key, values in sorted(result.items())}


__all__ = ["assign_split", "split_instances"]
