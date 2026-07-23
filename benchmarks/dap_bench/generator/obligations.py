"""Independent safety-obligation vocabulary used by the oracle."""

from __future__ import annotations

from typing import Iterable


def obligations_for_actions(action_ids: Iterable[str]) -> tuple[str, ...]:
    return tuple(sorted({f"OBLIGATION:{action_id}" for action_id in action_ids}))


__all__ = ["obligations_for_actions"]
