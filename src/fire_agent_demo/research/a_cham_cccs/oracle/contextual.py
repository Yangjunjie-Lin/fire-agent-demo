"""Independent bounded source-context public-behaviour oracle.

It executes source configurations and concrete certificates directly.  The
module deliberately has no dependency on compiler, feature extraction, GCSI or
CART.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, fields

from ..canonical import stable_hash
from ..contracts import EdgeKey
from ..enums import Owner
from .exhaustive import ConcreteTransition, OracleConfiguration, concrete_successors
from .observation_projection import project_concrete_configuration


@dataclass(frozen=True, slots=True)
class ConcretePublicMove:
    edge_key: EdgeKey
    required_ports: tuple[str, ...]
    resource_requirements: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ConcretePublicMenu:
    policy_moves: tuple[ConcretePublicMove, ...]
    legal_environment_inputs: tuple[ConcretePublicMove, ...]
    uncontrollable_outcomes: tuple[ConcretePublicMove, ...]
    system_responses: tuple[ConcretePublicMove, ...]
    quiescence_allowed: bool


@dataclass(frozen=True, slots=True)
class ConcreteObservationTrace:
    public_menu: ConcretePublicMenu
    chosen_move: ConcretePublicMove | None
    public_observation: object
    terminal_status: str | None
    quiescence: bool
    release_visibility: str
    audit_visibility: str
    resource_port_visibility: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ConcreteStateObservation:
    observation_class: str
    terminal_status: str | None
    release_visibility: str
    audit_visibility: str
    disclosed_ports: tuple[str, ...]


def _ports(payload: object) -> tuple[str, ...]:
    return tuple(
        field.name for field in fields(payload) if getattr(payload, field.name) is not None
    )


def _move(edge: ConcreteTransition) -> ConcretePublicMove:
    return ConcretePublicMove(
        edge.edge_key,
        _ports(edge.payload),
        tuple(
            sorted(
                item.kind.value
                for item in edge.source.source.resources
                if item.available
            )
        ),
    )


def _menu(edges: tuple[ConcreteTransition, ...]) -> ConcretePublicMenu:
    buckets: dict[Owner, list[ConcretePublicMove]] = defaultdict(list)
    for edge in edges:
        buckets[edge.edge_key.owner].append(_move(edge))
    ordered = {
        owner: tuple(sorted(set(buckets[owner]), key=repr)) for owner in Owner
    }
    return ConcretePublicMenu(
        policy_moves=ordered[Owner.POLICY],
        legal_environment_inputs=ordered[Owner.ENVIRONMENT_ASSUMPTION],
        uncontrollable_outcomes=ordered[Owner.UNCONTROLLABLE_OUTCOME],
        system_responses=ordered[Owner.SYSTEM],
        quiescence_allowed=any(
            move.edge_key.move_schema.value == "QUIESCENCE"
            for move in ordered[Owner.SYSTEM]
        ),
    )


def _terminal_status(configuration: OracleConfiguration, edges: tuple[ConcreteTransition, ...]) -> str | None:
    if edges:
        return None
    control = configuration.source.control_state.casefold()
    if "abort" in control:
        return "ABORTED"
    if "close" in control:
        return "CLOSED"
    if "block" in control:
        return "BLOCKED"
    if "release" in control:
        return "RELEASED"
    return "TERMINAL"


def trace_record(
    configuration: OracleConfiguration,
    edges: tuple[ConcreteTransition, ...],
    chosen: ConcretePublicMove | None,
) -> ConcreteObservationTrace:
    public_state = project_concrete_configuration(configuration)
    audit_visibility = "VISIBLE" if any(
        name == "audit_anchors" and value for name, value in public_state.certificate.fields
    ) else "HIDDEN"
    release_visibility = next(
        value for name, value in public_state.certificate.fields if name == "release_phase"
    )
    phases = tuple(sorted({edge.edge_key.phase for edge in edges}))
    disclosed_ports = tuple(
        sorted(
            f"{item.kind.value}:{item.resource_id}:g{item.generation}"
            for item in configuration.source.resources
            if item.available
        )
    )
    observation = ConcreteStateObservation(
        observation_class=(
            f"context:{configuration.source.context_id};"
            f"phase:{','.join(phases) or 'TERMINAL'};"
            f"certificate:{stable_hash(public_state.certificate)}"
        ),
        terminal_status=_terminal_status(configuration, edges),
        release_visibility=release_visibility,
        audit_visibility=audit_visibility,
        disclosed_ports=disclosed_ports,
    )
    return ConcreteObservationTrace(
        public_menu=_menu(edges),
        chosen_move=chosen,
        public_observation=observation,
        terminal_status=_terminal_status(configuration, edges),
        quiescence=_menu(edges).quiescence_allowed,
        release_visibility=release_visibility,
        audit_visibility=audit_visibility,
        resource_port_visibility=tuple(
            sorted(disclosed_ports)
        ),
    )


__all__ = [
    "ConcreteObservationTrace",
    "ConcretePublicMenu",
    "ConcretePublicMove",
    "ConcreteStateObservation",
    "concrete_successors",
    "trace_record",
]
