"""Declared public view of finite open-product states and edges."""

from __future__ import annotations

from dataclasses import fields

from ..canonical import stable_hash
from ..contracts import MovePayload
from ..enums import MoveKind, Owner
from ..open_product.model import OpenProductState, OpenProductTransition
from .contracts import PublicMenu, PublicMove, PublicObservation


def _ports(payload: MovePayload) -> tuple[str, ...]:
    return tuple(
        field.name for field in fields(payload) if getattr(payload, field.name) is not None
    )


def public_move(edge: OpenProductTransition) -> PublicMove:
    requirements = tuple(
        sorted(
            item.kind.value
            for item in edge.source.resource_state
            if item.available
        )
    )
    return PublicMove(edge.edge_key, _ports(edge.payload), requirements)


def public_menu(
    state: OpenProductState, outgoing: tuple[OpenProductTransition, ...]
) -> PublicMenu:
    buckets: dict[Owner, list[PublicMove]] = {owner: [] for owner in Owner}
    for edge in outgoing:
        buckets[edge.edge_key.owner].append(public_move(edge))
    ordered = {owner: tuple(sorted(set(values))) for owner, values in buckets.items()}
    quiescence = any(
        item.edge_key.move_schema is MoveKind.QUIESCENCE
        for item in ordered[Owner.SYSTEM]
    )
    return PublicMenu(
        policy_moves=ordered[Owner.POLICY],
        legal_environment_inputs=ordered[Owner.ENVIRONMENT_ASSUMPTION],
        uncontrollable_outcomes=ordered[Owner.UNCONTROLLABLE_OUTCOME],
        system_responses=ordered[Owner.SYSTEM],
        quiescence_allowed=quiescence,
    )


def _terminal_status(state: OpenProductState, outgoing: tuple[OpenProductTransition, ...]) -> str | None:
    if outgoing:
        return None
    name = state.context_state.control_state.casefold()
    if "abort" in name:
        return "ABORTED"
    if "close" in name:
        return "CLOSED"
    if "block" in name:
        return "BLOCKED"
    if "release" in name:
        return "RELEASED"
    return "TERMINAL"


def public_observation(
    state: OpenProductState, outgoing: tuple[OpenProductTransition, ...]
) -> PublicObservation:
    phase = tuple(sorted({item.edge_key.phase for item in outgoing}))
    ports = tuple(
        sorted(
            f"{item.kind.value}:{item.resource_id}:g{item.generation}"
            for item in state.resource_state
            if item.available
        )
    )
    audit_visible = "VISIBLE" if state.certificate_class.audit_anchors else "HIDDEN"
    return PublicObservation(
        observation_class=(
            f"context:{state.context_state.context_id};phase:{','.join(phase) or 'TERMINAL'};"
            f"certificate:{stable_hash(state.certificate_class)}"
        ),
        terminal_status=_terminal_status(state, outgoing),
        release_visibility=state.certificate_class.release_phase,
        audit_visibility=audit_visible,
        disclosed_ports=ports,
    )


__all__ = ["public_menu", "public_move", "public_observation"]
