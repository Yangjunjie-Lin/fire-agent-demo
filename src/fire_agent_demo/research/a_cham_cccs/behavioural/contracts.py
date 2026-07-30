"""Immutable contracts for raw and abstract finite behavioural semantics."""

from __future__ import annotations

from dataclasses import dataclass

from ..contracts import EdgeKey
from ..enums import Owner
from ..open_product.model import OpenProductState


@dataclass(frozen=True, slots=True, order=True)
class PublicMove:
    edge_key: EdgeKey
    required_ports: tuple[str, ...]
    resource_requirements: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PublicMenu:
    policy_moves: tuple[PublicMove, ...]
    legal_environment_inputs: tuple[PublicMove, ...]
    uncontrollable_outcomes: tuple[PublicMove, ...]
    system_responses: tuple[PublicMove, ...]
    quiescence_allowed: bool

    def moves_for(self, owner: Owner) -> tuple[PublicMove, ...]:
        if owner is Owner.POLICY:
            return self.policy_moves
        if owner is Owner.ENVIRONMENT_ASSUMPTION:
            return self.legal_environment_inputs
        if owner is Owner.UNCONTROLLABLE_OUTCOME:
            return self.uncontrollable_outcomes
        return self.system_responses


@dataclass(frozen=True, slots=True)
class PublicObservation:
    observation_class: str
    terminal_status: str | None
    release_visibility: str
    audit_visibility: str
    disclosed_ports: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class OwnerIndexedStep:
    owner: Owner
    edge_key: EdgeKey
    move: PublicMove
    observation: PublicObservation
    target: object


@dataclass(frozen=True, slots=True)
class RFECState:
    open_state: OpenProductState
    public_menu: PublicMenu
    public_observation: PublicObservation
    terminal_status: str | None
    quiescent: bool


@dataclass(frozen=True, slots=True)
class RFECTransition:
    source: RFECState
    target: RFECState
    step: OwnerIndexedStep
    context_transition_id: str


@dataclass(frozen=True, slots=True)
class RFEC:
    states: frozenset[RFECState]
    initial_states: frozenset[RFECState]
    transitions: frozenset[RFECTransition]


@dataclass(frozen=True, slots=True)
class GCSIAbstractionSpec:
    public_feature_fields: tuple[str, ...]
    public_port_fields: tuple[str, ...]
    public_resource_classes: tuple[str, ...]
    public_phase_fields: tuple[str, ...]
    public_commitment_fields: tuple[str, ...]
    abstraction_version: str


@dataclass(frozen=True, slots=True)
class GCSIState:
    signature: tuple[tuple[str, object], ...]
    abstraction_version: str


@dataclass(frozen=True, slots=True)
class GCSITransition:
    source: GCSIState
    target: GCSIState
    step: OwnerIndexedStep


@dataclass(frozen=True, slots=True)
class GCSI:
    spec: GCSIAbstractionSpec
    states: frozenset[GCSIState]
    initial_states: frozenset[GCSIState]
    transitions: frozenset[GCSITransition]
    fibres: dict[GCSIState, frozenset[RFECState]]


@dataclass(frozen=True, slots=True)
class FibredMarkovCounterexample:
    gcsi_state: GCSIState
    representative_1: RFECState
    representative_2: RFECState
    edge_key: EdgeKey | None
    enabledness_1: bool
    enabledness_2: bool
    observation_1: PublicObservation | None
    observation_2: PublicObservation | None
    target_class_1: tuple[GCSIState, ...]
    target_class_2: tuple[GCSIState, ...]


@dataclass(frozen=True, slots=True)
class FibredMarkovResult:
    valid: bool
    counterexamples: tuple[FibredMarkovCounterexample, ...]


@dataclass(frozen=True, slots=True)
class DistinguishingWitness:
    source_state: object
    replacement_state: object
    reason: str
    edge_sequence: tuple[EdgeKey, ...]
    owner_sequence: tuple[Owner, ...]
    observation_sequence: tuple[PublicObservation, ...]
    required_resource_ports: tuple[str, ...]
    realisation_status: str = "ARENA_ONLY_WITNESS"


@dataclass(frozen=True, slots=True)
class RemovedPair:
    source: GCSIState
    replacement: GCSIState
    reason: str
    witness: DistinguishingWitness


@dataclass(frozen=True, slots=True)
class CARTResult:
    preorder_pairs: frozenset[tuple[GCSIState, GCSIState]]
    equivalence_classes: tuple[frozenset[GCSIState], ...]
    iterations: int
    removed_pairs: tuple[RemovedPair, ...]
    distinguishing_witnesses: tuple[DistinguishingWitness, ...]

    def is_preorder(self, old: GCSIState, replacement: GCSIState) -> bool:
        return (old, replacement) in self.preorder_pairs

    def is_equivalent(self, left: GCSIState, right: GCSIState) -> bool:
        return self.is_preorder(left, right) and self.is_preorder(right, left)


__all__ = [
    "CARTResult",
    "DistinguishingWitness",
    "FibredMarkovCounterexample",
    "FibredMarkovResult",
    "GCSI",
    "GCSIAbstractionSpec",
    "GCSIState",
    "GCSITransition",
    "OwnerIndexedStep",
    "PublicMenu",
    "PublicMove",
    "PublicObservation",
    "RFEC",
    "RFECState",
    "RFECTransition",
    "RemovedPair",
]
