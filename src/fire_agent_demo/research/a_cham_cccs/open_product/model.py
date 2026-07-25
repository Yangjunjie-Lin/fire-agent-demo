"""U_S state and transition contracts without premature context erasure."""

from __future__ import annotations

from dataclasses import dataclass

from ..certificate.features import CertificateFeatureClass
from ..context.arena import ResourceState
from ..contracts import EdgeKey, MovePayload


@dataclass(frozen=True, slots=True, order=True)
class ContextStateKey:
    context_id: str
    control_state: str


@dataclass(frozen=True, slots=True)
class OpenProductState:
    context_state: ContextStateKey
    resource_state: ResourceState
    certificate_class: CertificateFeatureClass


@dataclass(frozen=True, slots=True)
class OpenProductTransition:
    source: OpenProductState
    target: OpenProductState
    edge_key: EdgeKey
    payload: MovePayload
    context_transition_id: str
    certificate_rule_id: str


@dataclass(frozen=True, slots=True)
class OpenProduct:
    states: frozenset[OpenProductState]
    initial_states: frozenset[OpenProductState]
    transitions: frozenset[OpenProductTransition]


__all__ = [
    "ContextStateKey",
    "OpenProduct",
    "OpenProductState",
    "OpenProductTransition",
]

