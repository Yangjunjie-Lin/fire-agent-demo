"""Owner-indexed finite greatest-fixed-point CART preorder and equivalence."""

from __future__ import annotations

from collections import defaultdict

from ..enums import Owner
from .contracts import CARTResult, DistinguishingWitness, GCSI, GCSIState, RemovedPair


def owner_menu_compatible(
    owner: Owner, old_moves: frozenset[object], replacement_moves: frozenset[object]
) -> bool:
    """The one-step menu variance used by CART replacement checking."""

    if owner is Owner.ENVIRONMENT_ASSUMPTION:
        return old_moves <= replacement_moves
    if owner is Owner.UNCONTROLLABLE_OUTCOME:
        return old_moves <= replacement_moves
    return old_moves == replacement_moves


def _outgoing(model: GCSI) -> dict[GCSIState, dict[Owner, dict[object, tuple[object, ...]]]]:
    grouped: dict[GCSIState, dict[Owner, dict[object, list[object]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list))
    )
    for edge in model.transitions:
        grouped[edge.source][edge.step.owner][edge.step.move].append(edge)
    return {
        state: {
            owner: {move: tuple(sorted(edges, key=repr)) for move, edges in by_move.items()}
            for owner, by_move in owners.items()
        }
        for state, owners in grouped.items()
    }


def _representative(model: GCSI, state: GCSIState) -> object:
    return min(model.fibres[state], key=repr)


def _witness(
    left: GCSIState,
    right: GCSIState,
    reason: str,
    edges: tuple[object, ...] = (),
) -> DistinguishingWitness:
    edge_sequence = tuple(edge.step.edge_key for edge in edges[:1])
    owner_sequence = tuple(edge.step.owner for edge in edges[:1])
    observation_sequence = tuple(edge.step.observation for edge in edges[:1])
    ports = tuple(sorted({port for edge in edges[:1] for port in edge.step.move.required_ports}))
    return DistinguishingWitness(
        source_state=left,
        replacement_state=right,
        reason=reason,
        edge_sequence=edge_sequence,
        owner_sequence=owner_sequence,
        observation_sequence=observation_sequence,
        required_resource_ports=ports,
    )


def _match_edges(
    source_edges: tuple[object, ...],
    replacement_edges: tuple[object, ...],
    relation: set[tuple[GCSIState, GCSIState]],
) -> tuple[str | None, tuple[object, ...]]:
    for edge in source_edges:
        matching_move = [item for item in replacement_edges if item.step.move == edge.step.move]
        if not matching_move:
            return "MENU_MISMATCH", (edge,)
        matching_observation = [
            item for item in matching_move if item.step.observation == edge.step.observation
        ]
        if not matching_observation:
            return "OBSERVATION_MISMATCH", (edge,)
        if not any((edge.target, item.target) in relation for item in matching_observation):
            return "TARGET_RELATION_FAILURE", (edge,)
    return None, ()


def _check_pair(
    model: GCSI,
    grouped: dict[GCSIState, dict[Owner, dict[object, tuple[object, ...]]]],
    relation: set[tuple[GCSIState, GCSIState]],
    left: GCSIState,
    right: GCSIState,
) -> tuple[str | None, tuple[object, ...]]:
    left_rep = _representative(model, left)
    right_rep = _representative(model, right)
    if left_rep.terminal_status != right_rep.terminal_status:
        return "TERMINAL_MISMATCH", ()
    if left_rep.quiescent != right_rep.quiescent:
        return "QUIESCENCE_MISMATCH", ()
    if left_rep.public_observation.disclosed_ports != right_rep.public_observation.disclosed_ports:
        return "RESOURCE_PORT_MISMATCH", ()
    if left_rep.public_observation != right_rep.public_observation:
        return "OBSERVATION_MISMATCH", ()
    left_by_owner = grouped.get(left, {})
    right_by_owner = grouped.get(right, {})

    # Policy guarantees are exact: a replacement cannot add or omit a public choice.
    policy_left = left_by_owner.get(Owner.POLICY, {})
    policy_right = right_by_owner.get(Owner.POLICY, {})
    if not owner_menu_compatible(
        Owner.POLICY, frozenset(policy_left), frozenset(policy_right)
    ):
        return "POLICY_GUARANTEE_FAILURE", tuple(
            edge for edges in (*policy_left.values(), *policy_right.values()) for edge in edges
        )
    reason, edges = _match_edges(
        tuple(edge for values in policy_left.values() for edge in values),
        tuple(edge for values in policy_right.values() for edge in values),
        relation,
    )
    if reason:
        return ("POLICY_GUARANTEE_FAILURE" if reason == "MENU_MISMATCH" else reason), edges

    # Assumptions are contravariant: replacement accepts at least old legal inputs.
    environment_left = left_by_owner.get(Owner.ENVIRONMENT_ASSUMPTION, {})
    environment_right = right_by_owner.get(Owner.ENVIRONMENT_ASSUMPTION, {})
    if not owner_menu_compatible(
        Owner.ENVIRONMENT_ASSUMPTION,
        frozenset(environment_left),
        frozenset(environment_right),
    ):
        missing = set(environment_left) - set(environment_right)
        return "ASSUMPTION_CONTRAVARIANCE_FAILURE", tuple(
            edge for move in missing for edge in environment_left[move]
        )
    reason, edges = _match_edges(
        tuple(edge for values in environment_left.values() for edge in values),
        tuple(edge for values in environment_right.values() for edge in values),
        relation,
    )
    if reason:
        return ("ASSUMPTION_CONTRAVARIANCE_FAILURE" if reason == "MENU_MISMATCH" else reason), edges

    # Every legal uncontrollable outcome is universally matched, not selected away.
    outcome_left = left_by_owner.get(Owner.UNCONTROLLABLE_OUTCOME, {})
    outcome_right = right_by_owner.get(Owner.UNCONTROLLABLE_OUTCOME, {})
    reason, edges = _match_edges(
        tuple(edge for values in outcome_left.values() for edge in values),
        tuple(edge for values in outcome_right.values() for edge in values),
        relation,
    )
    if reason:
        return ("UNCONTROLLABLE_OUTCOME_FAILURE" if reason == "MENU_MISMATCH" else reason), edges

    # System steps are deterministic public responses and therefore exact.
    system_left = left_by_owner.get(Owner.SYSTEM, {})
    system_right = right_by_owner.get(Owner.SYSTEM, {})
    if not owner_menu_compatible(
        Owner.SYSTEM, frozenset(system_left), frozenset(system_right)
    ):
        return "SYSTEM_RESPONSE_FAILURE", tuple(
            edge for edges in (*system_left.values(), *system_right.values()) for edge in edges
        )
    reason, edges = _match_edges(
        tuple(edge for values in system_left.values() for edge in values),
        tuple(edge for values in system_right.values() for edge in values),
        relation,
    )
    if reason:
        return ("SYSTEM_RESPONSE_FAILURE" if reason == "MENU_MISMATCH" else reason), edges
    return None, ()


def _equivalence_classes(
    states: frozenset[GCSIState], relation: set[tuple[GCSIState, GCSIState]]
) -> tuple[frozenset[GCSIState], ...]:
    remaining = set(states)
    classes = []
    while remaining:
        seed = min(remaining, key=repr)
        equivalent = {
            item
            for item in remaining
            if (seed, item) in relation and (item, seed) in relation
        }
        classes.append(frozenset(equivalent))
        remaining -= equivalent
    return tuple(sorted(classes, key=repr))


def cart_preorder(model: GCSI) -> CARTResult:
    """Compute R_0 = all pairs and iteratively remove failing owner-indexed pairs."""

    grouped = _outgoing(model)
    relation = {(left, right) for left in model.states for right in model.states}
    removed: list[RemovedPair] = []
    iterations = 0
    while True:
        iterations += 1
        to_remove: list[RemovedPair] = []
        for left, right in sorted(relation, key=repr):
            reason, edges = _check_pair(model, grouped, relation, left, right)
            if reason is not None:
                witness = _witness(left, right, reason, edges)
                to_remove.append(RemovedPair(left, right, reason, witness))
        if not to_remove:
            break
        removed.extend(to_remove)
        relation -= {(item.source, item.replacement) for item in to_remove}
    witnesses = tuple(item.witness for item in removed)
    return CARTResult(
        preorder_pairs=frozenset(relation),
        equivalence_classes=_equivalence_classes(model.states, relation),
        iterations=iterations,
        removed_pairs=tuple(removed),
        distinguishing_witnesses=witnesses,
    )


def cart_equivalence(model: GCSI) -> CARTResult:
    return cart_preorder(model)


CARTPreorder = cart_preorder
CARTEquivalence = cart_equivalence

__all__ = [
    "CARTEquivalence",
    "CARTPreorder",
    "cart_equivalence",
    "cart_preorder",
    "owner_menu_compatible",
]
