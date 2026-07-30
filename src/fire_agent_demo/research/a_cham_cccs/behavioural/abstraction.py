"""Independently declared GCSI abstraction over RFEC public separators.

The implementation is intentionally one-way: it reads an RFEC state and a
frozen specification only.  CART, testing results, witnesses and histories are
not inputs to this construction.
"""

from __future__ import annotations

from collections import defaultdict

from .contracts import GCSI, GCSIAbstractionSpec, GCSIState, GCSITransition, OwnerIndexedStep, RFEC


DEFAULT_GCSI_SPEC = GCSIAbstractionSpec(
    public_feature_fields=("certificate_class", "release_visibility", "audit_visibility"),
    public_port_fields=("disclosed_ports", "menu"),
    public_resource_classes=("resource_ports",),
    public_phase_fields=("context_id", "phase", "terminal_status", "quiescence"),
    public_commitment_fields=("observation_class",),
    abstraction_version="a_cham_cccs_gcsi_v1",
)


def _separator_values(state: object) -> dict[str, object]:
    open_state = getattr(state, "open_state")
    observation = getattr(state, "public_observation")
    return {
        "certificate_class": open_state.certificate_class,
        "release_visibility": observation.release_visibility,
        "audit_visibility": observation.audit_visibility,
        "disclosed_ports": observation.disclosed_ports,
        "menu": getattr(state, "public_menu"),
        "resource_ports": tuple(
            (item.resource_id, item.kind.value, item.generation, item.available)
            for item in open_state.resource_state
        ),
        "context_id": open_state.context_state.context_id,
        "phase": tuple(
            sorted(
                {
                    move.edge_key.phase
                    for owner in ("policy_moves", "legal_environment_inputs", "uncontrollable_outcomes", "system_responses")
                    for move in getattr(getattr(state, "public_menu"), owner)
                }
            )
        ),
        "terminal_status": getattr(state, "terminal_status"),
        "quiescence": getattr(state, "quiescent"),
        "observation_class": observation.observation_class,
    }


def alpha_gcsi(state: object, spec: GCSIAbstractionSpec = DEFAULT_GCSI_SPEC) -> GCSIState:
    """Map one RFEC state using only predeclared public separator fields."""

    values = _separator_values(state)
    requested = (
        *spec.public_feature_fields,
        *spec.public_port_fields,
        *spec.public_resource_classes,
        *spec.public_phase_fields,
        *spec.public_commitment_fields,
    )
    unknown = sorted(set(requested) - set(values))
    if unknown:
        raise ValueError(f"GCSI spec requests undeclared public fields: {unknown}")
    return GCSIState(
        signature=tuple((field, values[field]) for field in requested),
        abstraction_version=spec.abstraction_version,
    )


def build_gcsi(rfec: RFEC, spec: GCSIAbstractionSpec = DEFAULT_GCSI_SPEC) -> GCSI:
    state_map = {state: alpha_gcsi(state, spec) for state in rfec.states}
    fibres: dict[GCSIState, set[object]] = defaultdict(set)
    for state, abstract_state in state_map.items():
        fibres[abstract_state].add(state)
    transitions = frozenset(
        GCSITransition(
            source=state_map[edge.source],
            target=state_map[edge.target],
            step=OwnerIndexedStep(
                owner=edge.step.owner,
                edge_key=edge.step.edge_key,
                move=edge.step.move,
                observation=edge.step.observation,
                target=state_map[edge.target],
            ),
        )
        for edge in rfec.transitions
    )
    return GCSI(
        spec=spec,
        states=frozenset(fibres),
        initial_states=frozenset(state_map[item] for item in rfec.initial_states),
        transitions=transitions,
        fibres={key: frozenset(value) for key, value in fibres.items()},
    )


BuildGCSI = build_gcsi

__all__ = ["DEFAULT_GCSI_SPEC", "BuildGCSI", "alpha_gcsi", "build_gcsi"]
