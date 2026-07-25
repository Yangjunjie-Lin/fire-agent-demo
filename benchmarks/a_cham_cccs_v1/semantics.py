"""Stable semantic digests for finite state and transition relations."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from fire_agent_demo.research.a_cham_cccs.canonical import canonical_json, stable_hash


def relation_digest(values: Iterable[Any]) -> str:
    records = tuple(sorted(canonical_json(item) for item in values))
    return stable_hash(records)


__all__ = ["relation_digest"]

