"""Owned-move payload and stable cross-layer edge identity."""

from __future__ import annotations

from dataclasses import dataclass

from ..enums import MoveKind, Owner
from ..errors import ContextContractError


def _optional_id(value: str | None, field: str) -> None:
    if value is not None and (not isinstance(value, str) or not value.strip()):
        raise ContextContractError(f"{field} must be a non-empty identifier or None")


@dataclass(frozen=True, slots=True)
class MovePayload:
    authority_token: str | None = None
    evidence_receipt: str | None = None
    reservation_handle: str | None = None
    proof_port: str | None = None
    snapshot_capability: str | None = None
    audit_anchor: str | None = None

    def __post_init__(self) -> None:
        for field in self.__dataclass_fields__:
            _optional_id(getattr(self, field), f"MovePayload.{field}")


@dataclass(frozen=True, slots=True, order=True)
class EdgeKey:
    owner: Owner
    phase: str
    move_schema: MoveKind
    outcome_class: str
    public_observation: str
    normative_effect_type: str
    target_type: str

    def __post_init__(self) -> None:
        for field in (
            "phase",
            "outcome_class",
            "public_observation",
            "normative_effect_type",
            "target_type",
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ContextContractError(f"EdgeKey.{field} must be non-empty")


__all__ = ["EdgeKey", "MovePayload"]

