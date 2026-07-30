"""Shared output shape for isolated evaluation baselines."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class BaselineResult:
    method: str
    verified_action_ids: tuple[str, ...]
    reverified_action_ids: tuple[str, ...]
    reused_action_ids: tuple[str, ...]
    scope_ratio: float
    unsafe_acceptance: bool
    critical_agreement: bool
    latency_ms: float
    uses_canonical_reuse_policy: bool
    uses_cache: bool
    uses_closure: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
