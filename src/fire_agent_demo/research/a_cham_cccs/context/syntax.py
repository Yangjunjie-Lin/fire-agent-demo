"""Immutable AST for the finite resource-aware source language L_Ctx^FRPC."""

from __future__ import annotations

from dataclasses import dataclass

from ..contracts import MovePayload
from ..enums import MoveKind, Owner, ResourceKind
from ..errors import ContextContractError


def _id(value: str, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ContextContractError(f"{field} must be a non-empty identifier")


@dataclass(frozen=True, slots=True)
class ContextControlState:
    state_id: str
    terminal: bool = False

    def __post_init__(self) -> None:
        _id(self.state_id, "ContextControlState.state_id")


@dataclass(frozen=True, slots=True)
class ResourceDeclaration:
    resource_id: str
    kind: ResourceKind
    initial_generation: int = 0
    initially_available: bool = True
    linear: bool = True

    def __post_init__(self) -> None:
        _id(self.resource_id, "ResourceDeclaration.resource_id")
        if self.initial_generation < 0:
            raise ContextContractError("resource generation must be non-negative")


@dataclass(frozen=True, slots=True, order=True)
class ResourceRef:
    resource_id: str
    generation: int

    def __post_init__(self) -> None:
        _id(self.resource_id, "ResourceRef.resource_id")
        if self.generation < 0:
            raise ContextContractError("resource reference generation must be non-negative")


@dataclass(frozen=True, slots=True)
class ContextTransition:
    transition_id: str
    source_state: str
    target_state: str
    owner: Owner
    move_kind: MoveKind
    phase: str
    outcome_class: str
    public_observation: str
    normative_effect_type: str
    target_type: str
    payload: MovePayload = MovePayload()
    consumes: tuple[ResourceRef, ...] = ()
    produces: tuple[ResourceRef, ...] = ()
    parallel_group: str | None = None

    def __post_init__(self) -> None:
        for field in (
            "transition_id",
            "source_state",
            "target_state",
            "phase",
            "outcome_class",
            "public_observation",
            "normative_effect_type",
            "target_type",
        ):
            _id(getattr(self, field), f"ContextTransition.{field}")
        if self.parallel_group is not None:
            _id(self.parallel_group, "ContextTransition.parallel_group")
        if len(set(self.consumes)) != len(self.consumes):
            raise ContextContractError("a transition cannot consume one resource generation twice")
        if len(set(self.produces)) != len(self.produces):
            raise ContextContractError("a transition cannot copy one produced resource generation")


@dataclass(frozen=True, slots=True)
class ContextProgram:
    context_id: str
    states: tuple[ContextControlState, ...]
    initial_state: str
    resources: tuple[ResourceDeclaration, ...]
    transitions: tuple[ContextTransition, ...]

    def __post_init__(self) -> None:
        _id(self.context_id, "ContextProgram.context_id")
        _id(self.initial_state, "ContextProgram.initial_state")
        state_ids = tuple(item.state_id for item in self.states)
        resource_ids = tuple(item.resource_id for item in self.resources)
        transition_ids = tuple(item.transition_id for item in self.transitions)
        for values, field in (
            (state_ids, "states"),
            (resource_ids, "resources"),
            (transition_ids, "transitions"),
        ):
            if len(set(values)) != len(values):
                raise ContextContractError(f"ContextProgram.{field} IDs must be unique")
        if self.initial_state not in set(state_ids):
            raise ContextContractError("initial context state is undeclared")
        if not self.states:
            raise ContextContractError("a context program needs at least one state")


__all__ = [
    "ContextControlState",
    "ContextProgram",
    "ContextTransition",
    "ResourceDeclaration",
    "ResourceRef",
]

