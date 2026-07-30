"""Strategy-union reachability as a least fixed point over the open product."""

from __future__ import annotations

from collections import defaultdict

from .model import OpenProduct, OpenProductState, OpenProductTransition


def universal_reachability(product: OpenProduct) -> frozenset[OpenProductState]:
    """Compute mu X.(Init_S union Post_U_S(X)); this is not strategy equivalence."""

    outgoing: dict[OpenProductState, list[OpenProductState]] = defaultdict(list)
    for transition in product.transitions:
        outgoing[transition.source].append(transition.target)
    reachable = set(product.initial_states)
    frontier = set(product.initial_states)
    while frontier:
        next_frontier = {
            target
            for source in frontier
            for target in outgoing[source]
            if target not in reachable
        }
        reachable.update(next_frontier)
        frontier = next_frontier
    return frozenset(reachable)


def reachable_transitions(product: OpenProduct) -> frozenset[OpenProductTransition]:
    reachable = universal_reachability(product)
    return frozenset(
        item
        for item in product.transitions
        if item.source in reachable and item.target in reachable
    )


def reachable_move_traces(product: OpenProduct, max_depth: int) -> frozenset[tuple[str, ...]]:
    """Enumerate bounded traces without erasing the context coordinate."""

    outgoing: dict[OpenProductState, list[OpenProductTransition]] = defaultdict(list)
    for transition in product.transitions:
        outgoing[transition.source].append(transition)
    frontier = {(state, ()) for state in product.initial_states}
    traces = {()}
    for _ in range(max_depth):
        next_frontier = set()
        for state, trace in frontier:
            for edge in outgoing[state]:
                next_trace = (*trace, edge.edge_key.move_schema.value)
                traces.add(next_trace)
                next_frontier.add((edge.target, next_trace))
        frontier = next_frontier
    return frozenset(traces)


__all__ = ["reachable_move_traces", "reachable_transitions", "universal_reachability"]

