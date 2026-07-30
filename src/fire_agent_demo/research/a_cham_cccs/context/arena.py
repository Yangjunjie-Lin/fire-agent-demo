"""Compiled finite context arena preserving control and resource state."""

from __future__ import annotations

from dataclasses import dataclass

from ..contracts import EdgeKey, MovePayload
from ..enums import ResourceKind
from .syntax import ResourceDeclaration, ResourceRef


@dataclass(frozen=True, slots=True, order=True)
class ResourceCell:
    resource_id: str
    kind: ResourceKind
    generation: int
    available: bool


ResourceState = tuple[ResourceCell, ...]


@dataclass(frozen=True, slots=True, order=True)
class ArenaState:
    context_id: str
    control_state: str
    resources: ResourceState


@dataclass(frozen=True, slots=True)
class ArenaTransition:
    transition_id: str
    source: ArenaState
    target: ArenaState
    edge_key: EdgeKey
    payload: MovePayload
    consumes: tuple[ResourceRef, ...]
    produces: tuple[ResourceRef, ...]
    parallel_group: str | None


@dataclass(frozen=True, slots=True)
class ContextArena:
    context_id: str
    initial_state: ArenaState
    states: tuple[ArenaState, ...]
    transitions: tuple[ArenaTransition, ...]
    resource_declarations: tuple[ResourceDeclaration, ...]


__all__ = [
    "ArenaState",
    "ArenaTransition",
    "ContextArena",
    "ResourceCell",
    "ResourceState",
]

