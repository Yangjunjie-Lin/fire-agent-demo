"""Deterministic invalidation configuration."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from ..contracts.common import stable_hash


ENGINE_NAME = "a_cham_invalidation_engine"
ENGINE_VERSION = "1.0.0"


@dataclass(frozen=True, slots=True)
class InvalidationConfig:
    engine_name: str = ENGINE_NAME
    engine_version: str = ENGINE_VERSION
    reject_events_older_than_graph: bool = True
    critical_unknown_revokes_release: bool = True
    resource_change_default_recheck: bool = True

    def config_hash(self) -> str:
        return stable_hash(asdict(self))


__all__ = ["ENGINE_NAME", "ENGINE_VERSION", "InvalidationConfig"]
