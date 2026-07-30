"""Owner-indexed finite coalgebra helpers.

RFEC and GCSI transitions retain owner tags rather than flattening all choices
into ordinary nondeterminism.
"""

from __future__ import annotations

from collections import defaultdict

from ..enums import Owner


def owner_indexed_steps(model: object) -> dict[object, dict[Owner, tuple[object, ...]]]:
    result: dict[object, dict[Owner, list[object]]] = defaultdict(lambda: defaultdict(list))
    for transition in getattr(model, "transitions"):
        result[transition.source][transition.step.owner].append(transition.step)
    return {
        state: {owner: tuple(sorted(steps, key=repr)) for owner, steps in owners.items()}
        for state, owners in result.items()
    }


__all__ = ["owner_indexed_steps"]
