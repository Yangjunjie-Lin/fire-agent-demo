"""Monotone status degradation for one invalidation run."""

from __future__ import annotations

from ..graph import AssuranceStatus


def transition_status(
    current: AssuranceStatus | str,
    proposed: AssuranceStatus | str,
    *,
    allow_recovery: bool = False,
) -> AssuranceStatus:
    before = AssuranceStatus(current)
    after = AssuranceStatus(proposed)
    if before is AssuranceStatus.INVALID:
        return before
    if after is AssuranceStatus.VALID and not allow_recovery:
        return before
    if after is AssuranceStatus.INVALID:
        return after
    if before is AssuranceStatus.CONFLICTED:
        return before
    if after is AssuranceStatus.CONFLICTED:
        return after
    if before is AssuranceStatus.UNKNOWN:
        return before
    return after


__all__ = ["transition_status"]
