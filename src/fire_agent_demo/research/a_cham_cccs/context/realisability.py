"""Bounded realisation of typed finite arena strategies back into source contexts."""

from __future__ import annotations

from dataclasses import dataclass

from ..errors import ContextTypeError
from .arena import ContextArena
from .compiler import compile_context
from .syntax import ContextControlState, ContextProgram, ContextTransition


@dataclass(frozen=True, slots=True)
class TypedFiniteArenaStrategy:
    arena: ContextArena
    selected_transition_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        known = {item.transition_id for item in self.arena.transitions}
        if not self.selected_transition_ids or not set(self.selected_transition_ids) <= known:
            raise ContextTypeError("strategy selection must be non-empty and arena-local")


def realise_arena_strategy(strategy: TypedFiniteArenaStrategy) -> ContextProgram:
    selected = set(strategy.selected_transition_ids)
    arena_edges = [
        item for item in strategy.arena.transitions if item.transition_id in selected
    ]
    by_id = {}
    for edge in arena_edges:
        source = edge.source.control_state
        target = edge.target.control_state
        transition = ContextTransition(
            transition_id=edge.transition_id,
            source_state=source,
            target_state=target,
            owner=edge.edge_key.owner,
            move_kind=edge.edge_key.move_schema,
            phase=edge.edge_key.phase,
            outcome_class=edge.edge_key.outcome_class,
            public_observation=edge.edge_key.public_observation,
            normative_effect_type=edge.edge_key.normative_effect_type,
            target_type=edge.edge_key.target_type,
            payload=edge.payload,
            consumes=edge.consumes,
            produces=edge.produces,
            parallel_group=edge.parallel_group,
        )
        previous = by_id.setdefault(edge.transition_id, transition)
        if previous != transition:
            raise ContextTypeError(
                f"arena transition {edge.transition_id} has no single finite source realiser"
            )
    used_states = {
        strategy.arena.initial_state.control_state,
        *(edge.source.control_state for edge in arena_edges),
        *(edge.target.control_state for edge in arena_edges),
    }
    outgoing = {edge.source.control_state for edge in arena_edges}
    program = ContextProgram(
        context_id=strategy.arena.context_id,
        states=tuple(
            ContextControlState(item, terminal=item not in outgoing)
            for item in sorted(used_states)
        ),
        initial_state=strategy.arena.initial_state.control_state,
        resources=strategy.arena.resource_declarations,
        transitions=tuple(by_id[key] for key in sorted(by_id)),
    )
    realised = compile_context(program)
    expected = {
        (item.transition_id, item.source, item.target, item.edge_key)
        for item in arena_edges
    }
    actual = {
        (item.transition_id, item.source, item.target, item.edge_key)
        for item in realised.transitions
    }
    if actual != expected:
        raise ContextTypeError("realised source strategy does not reproduce the selected arena")
    return program


__all__ = ["TypedFiniteArenaStrategy", "realise_arena_strategy"]
