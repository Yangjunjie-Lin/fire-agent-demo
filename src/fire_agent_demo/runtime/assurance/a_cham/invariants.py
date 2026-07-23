"""Runtime evidence for the no-stale-plan-persistence property."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class StalePlanInvariantCheck:
    checkpoint: str
    critical_assurance_lost: bool
    release_requested: bool
    release_eligible: bool
    satisfied: bool
    reason_codes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def critical_assurance_lost(invalidation_result: Any | None) -> bool:
    if invalidation_result is None:
        return False
    return bool(
        getattr(invalidation_result, "critical_assurance_lost", False)
        or getattr(invalidation_result, "hard_block_detected", False)
        or getattr(invalidation_result, "invalidated_obligation_ids", ())
        or getattr(invalidation_result, "unknown_obligation_ids", ())
        or getattr(invalidation_result, "conflicted_obligation_ids", ())
    )


def check_no_stale_plan_persistence(
    checkpoint: str,
    *,
    invalidation_result: Any | None,
    release_requested: bool,
) -> StalePlanInvariantCheck:
    lost = critical_assurance_lost(invalidation_result)
    eligible = bool(release_requested and not lost)
    satisfied = not (lost and eligible)
    reasons = ("CRITICAL_ASSURANCE_LOST",) if lost else ("ASSURANCE_RETAINED",)
    return StalePlanInvariantCheck(
        checkpoint=checkpoint,
        critical_assurance_lost=lost,
        release_requested=release_requested,
        release_eligible=eligible,
        satisfied=satisfied,
        reason_codes=reasons,
    )


def assert_no_stale_plan_persistence(check: StalePlanInvariantCheck) -> None:
    if not check.satisfied:
        raise RuntimeError(
            f"stale plan release invariant failed at {check.checkpoint}"
        )


__all__ = [
    "StalePlanInvariantCheck",
    "assert_no_stale_plan_persistence",
    "check_no_stale_plan_persistence",
    "critical_assurance_lost",
]
