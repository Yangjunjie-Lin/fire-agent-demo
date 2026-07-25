import pytest

from fire_agent_demo.research.a_cham_cccs.context.arena import (
    ArenaState,
    ArenaTransition,
    ContextArena,
    ResourceCell,
)
from fire_agent_demo.research.a_cham_cccs.context.realisability import (
    StrategyChoiceKey,
    TypedFiniteArenaStrategy,
    realise_arena_strategy,
)
from fire_agent_demo.research.a_cham_cccs.context.syntax import ResourceDeclaration, ResourceRef
from fire_agent_demo.research.a_cham_cccs.contracts import EdgeKey, MovePayload
from fire_agent_demo.research.a_cham_cccs.enums import MoveKind, Owner, ResourceKind
from fire_agent_demo.research.a_cham_cccs.errors import ContextTypeError


def test_same_transition_schema_is_distinguished_at_two_resource_generations():
    cell0 = (ResourceCell("authority", ResourceKind.AUTHORITY_TOKEN, 0, True),)
    cell1 = (ResourceCell("authority", ResourceKind.AUTHORITY_TOKEN, 1, True),)
    spent0 = (ResourceCell("authority", ResourceKind.AUTHORITY_TOKEN, 0, False),)
    spent1 = (ResourceCell("authority", ResourceKind.AUTHORITY_TOKEN, 1, False),)
    key = EdgeKey(Owner.POLICY, "P", MoveKind.PUBLIC_POLICY_REQUEST, "OK", "same", "choose", "PUBLIC")
    edges = (
        ArenaTransition("choose", ArenaState("K", "s", cell0), ArenaState("K", "d0", spent0), key, MovePayload(), (ResourceRef("authority", 0),), (), None),
        ArenaTransition("choose", ArenaState("K", "s", cell1), ArenaState("K", "d1", spent1), key, MovePayload(), (ResourceRef("authority", 1),), (), None),
    )
    arena = ContextArena(
        "K",
        edges[0].source,
        (edges[0].source, edges[1].source, edges[0].target, edges[1].target),
        edges,
        (ResourceDeclaration("authority", ResourceKind.AUTHORITY_TOKEN),),
    )
    assert StrategyChoiceKey.from_edge(edges[0]) != StrategyChoiceKey.from_edge(edges[1])
    realised = realise_arena_strategy(
        TypedFiniteArenaStrategy(arena, selected_choices=(StrategyChoiceKey.from_edge(edges[0]),))
    )
    assert len(realised.transitions) == 1
    with pytest.raises(ContextTypeError, match="single finite source realiser"):
        realise_arena_strategy(TypedFiniteArenaStrategy(arena, selected_transition_ids=("choose",)))
