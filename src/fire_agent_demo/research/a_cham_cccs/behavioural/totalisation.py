"""Explicit owner-preserving totalisation for unavailable public requests."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ..enums import Owner
from .contracts import PublicMenu, PublicMove


class TotalisationKind(str, Enum):
    DISABLED = "DISABLED"
    ASSUMPTION_VIOLATION = "ASSUMPTION_VIOLATION"
    INVALID_OUTCOME = "INVALID_OUTCOME"
    INVALID_POLICY_MOVE = "INVALID_POLICY_MOVE"
    QUIESCENT = "QUIESCENT"


@dataclass(frozen=True, slots=True)
class TotalisedResult:
    owner: Owner
    kind: TotalisationKind
    public_observation: str


def totalise_requested_move(
    menu: PublicMenu, owner: Owner, move: PublicMove | None
) -> TotalisedResult | None:
    """Return a visible exceptional result only for an actually unavailable request."""

    if move is None and owner is Owner.SYSTEM and menu.quiescence_allowed:
        return TotalisedResult(owner, TotalisationKind.QUIESCENT, "QUIESCENT")
    if move is not None and move in menu.moves_for(owner):
        return None
    if owner is Owner.ENVIRONMENT_ASSUMPTION:
        kind = TotalisationKind.ASSUMPTION_VIOLATION
    elif owner is Owner.UNCONTROLLABLE_OUTCOME:
        kind = TotalisationKind.INVALID_OUTCOME
    elif owner is Owner.POLICY:
        kind = TotalisationKind.INVALID_POLICY_MOVE
    else:
        kind = TotalisationKind.DISABLED
    return TotalisedResult(owner, kind, kind.value)


__all__ = ["TotalisationKind", "TotalisedResult", "totalise_requested_move"]
