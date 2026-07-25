"""Bounded realisation of typed finite arena strategies back into source contexts."""

from __future__ import annotations

from dataclasses import dataclass

from ..errors import ContextTypeError
from .arena import ArenaTransition, ContextArena, ResourceState
from .compiler import compile_context
from .syntax import ContextControlState, ContextProgram, ContextTransition


@dataclass(frozen=True, slots=True)
class StrategyChoiceKey:
    """A policy decision is indexed by its concrete finite source state.

    Transition identifiers name schemas, not choices.  A schema may recur after
    resource regeneration, so using its identifier alone silently merges two
    source decisions.
    """

    context_id: str
    source_control_state: str
    source_resource_signature: ResourceState
    edge_key: object
    transition_id: str

    @classmethod
    def from_edge(cls, edge: ArenaTransition) -> "StrategyChoiceKey":
        return cls(
            context_id=edge.source.context_id,
            source_control_state=edge.source.control_state,
            source_resource_signature=edge.source.resources,
            edge_key=edge.edge_key,
            transition_id=edge.transition_id,
        )


def _choice_key(edge: ArenaTransition) -> StrategyChoiceKey:
    return StrategyChoiceKey.from_edge(edge)


@dataclass(frozen=True, slots=True)
class TypedFiniteArenaStrategy:
    arena: ContextArena
    selected_choices: tuple[StrategyChoiceKey, ...] = ()
    # Legacy input is deliberately retained only to read prior Batch 1 fixtures.
    selected_transition_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        known = {_choice_key(item) for item in self.arena.transitions}
        if self.selected_choices and self.selected_transition_ids:
            raise ContextTypeError("use source-indexed choices or legacy transition IDs, not both")
        if self.selected_choices:
            if len(set(self.selected_choices)) != len(self.selected_choices):
                raise ContextTypeError("strategy choice keys must be unique")
            if not set(self.selected_choices) <= known:
                raise ContextTypeError("strategy choice must be arena-local")
        elif not self.selected_transition_ids or not set(self.selected_transition_ids) <= {
            item.transition_id for item in self.arena.transitions
        }:
            raise ContextTypeError("strategy selection must be non-empty and arena-local")
        selected = self.selected_edges
        for state in self.arena.states:
            selected_policy = [
                item
                for item in selected
                if item.source == state and item.edge_key.owner.value == "POLICY"
            ]
            if len(selected_policy) > 1:
                raise ContextTypeError("a deterministic policy selects at most one edge per state")
        mandatory = {
            _choice_key(item)
            for item in self.arena.transitions
            if item.edge_key.owner.value != "POLICY"
        }
        if not mandatory <= {_choice_key(item) for item in selected}:
            raise ContextTypeError("environment and uncontrollable edges cannot be deleted")

    @property
    def selected_edges(self) -> tuple[ArenaTransition, ...]:
        if self.selected_choices:
            selected = set(self.selected_choices)
            return tuple(item for item in self.arena.transitions if _choice_key(item) in selected)
        selected_ids = set(self.selected_transition_ids)
        return tuple(item for item in self.arena.transitions if item.transition_id in selected_ids)


def realise_arena_strategy(strategy: TypedFiniteArenaStrategy) -> ContextProgram:
    arena_edges = list(strategy.selected_edges)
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


__all__ = [
    "StrategyChoiceKey",
    "TypedFiniteArenaStrategy",
    "realise_arena_strategy",
]
