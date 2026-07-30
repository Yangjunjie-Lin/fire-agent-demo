"""Raw Finite Execution Coalgebra construction without quotienting."""

from __future__ import annotations

from collections import defaultdict

from ..open_product.model import OpenProduct
from ..open_product.reachability import reachable_transitions, universal_reachability
from .contracts import OwnerIndexedStep, RFEC, RFECState, RFECTransition
from .public_semantics import public_menu, public_move, public_observation


def build_rfec(open_product: OpenProduct) -> RFEC:
    """Retain every reachable product state and stable EdgeKey-labelled step."""

    reachable_states = universal_reachability(open_product)
    reachable_edges = reachable_transitions(open_product)
    outgoing: dict[object, list[object]] = defaultdict(list)
    for edge in reachable_edges:
        outgoing[edge.source].append(edge)
    state_map = {
        state: RFECState(
            open_state=state,
            public_menu=public_menu(state, tuple(outgoing[state])),
            public_observation=public_observation(state, tuple(outgoing[state])),
            terminal_status=public_observation(state, tuple(outgoing[state])).terminal_status,
            quiescent=any(
                edge.edge_key.move_schema.value == "QUIESCENCE" for edge in outgoing[state]
            ),
        )
        for state in reachable_states
    }
    transitions = frozenset(
        RFECTransition(
            source=state_map[edge.source],
            target=state_map[edge.target],
            step=OwnerIndexedStep(
                owner=edge.edge_key.owner,
                edge_key=edge.edge_key,
                move=public_move(edge),
                observation=state_map[edge.target].public_observation,
                target=state_map[edge.target],
            ),
            context_transition_id=edge.context_transition_id,
        )
        for edge in reachable_edges
    )
    return RFEC(
        states=frozenset(state_map.values()),
        initial_states=frozenset(state_map[item] for item in open_product.initial_states),
        transitions=transitions,
    )


BuildRFEC = build_rfec

__all__ = ["BuildRFEC", "build_rfec"]
