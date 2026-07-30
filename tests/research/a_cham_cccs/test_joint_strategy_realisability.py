from dataclasses import replace

import pytest

from fire_agent_demo.research.a_cham_cccs.context.compiler import compile_context
from fire_agent_demo.research.a_cham_cccs.context.realisability import (
    TypedFiniteArenaStrategy,
    realise_arena_strategy,
)
from fire_agent_demo.research.a_cham_cccs.context.syntax import (
    ContextControlState,
    ContextProgram,
    ContextTransition,
    ResourceDeclaration,
    ResourceRef,
)
from fire_agent_demo.research.a_cham_cccs.context.type_system import check_context_program
from fire_agent_demo.research.a_cham_cccs.enums import MoveKind, Owner, ResourceKind
from fire_agent_demo.research.a_cham_cccs.errors import ContextContractError, ContextTypeError


def _transition(transition_id, source, target, consumes, produces=(), parallel_group=None):
    return ContextTransition(
        transition_id,
        source,
        target,
        Owner.SYSTEM,
        MoveKind.REPAIR,
        "RECOVERY",
        "SUCCESS",
        transition_id,
        "REPAIR",
        "CONTEXT",
        consumes=consumes,
        produces=produces,
        parallel_group=parallel_group,
    )


def _base(transitions, states=("s0", "s1", "s2")):
    return ContextProgram(
        context_id="strategy",
        states=tuple(ContextControlState(item) for item in states),
        initial_state="s0",
        resources=(ResourceDeclaration("authority", ResourceKind.AUTHORITY_TOKEN),),
        transitions=tuple(transitions),
    )


def test_complete_compiled_strategy_has_a_bounded_source_realiser():
    program = _base(
        (
            _transition(
                "first",
                "s0",
                "s1",
                (ResourceRef("authority", 0),),
                (ResourceRef("authority", 1),),
            ),
            _transition("second", "s1", "s2", (ResourceRef("authority", 1),)),
        )
    )
    arena = compile_context(program)
    realised = realise_arena_strategy(
        TypedFiniteArenaStrategy(
            arena=arena,
            selected_transition_ids=tuple(item.transition_id for item in arena.transitions),
        )
    )
    assert compile_context(realised) == arena


def test_stale_generation_and_post_close_reuse_fail_whole_strategy_check():
    program = _base(
        (
            _transition("close", "s0", "s1", (ResourceRef("authority", 0),)),
            _transition("reuse", "s1", "s2", (ResourceRef("authority", 0),)),
        )
    )
    with pytest.raises(ContextTypeError, match="whole-strategy"):
        check_context_program(program)


def test_parallel_branches_cannot_duplicate_one_linear_authority():
    program = _base(
        (
            _transition(
                "left",
                "s0",
                "s1",
                (ResourceRef("authority", 0),),
                parallel_group="fork",
            ),
            _transition(
                "right",
                "s0",
                "s2",
                (ResourceRef("authority", 0),),
                parallel_group="fork",
            ),
        )
    )
    with pytest.raises(ContextTypeError, match="duplicates linear consumption"):
        check_context_program(program)


def test_evidence_receipt_cannot_be_copied_by_one_transition():
    ref = ResourceRef("authority", 1)
    with pytest.raises(ContextContractError, match="copy"):
        replace(
            _transition("copy", "s0", "s1", (ResourceRef("authority", 0),)),
            produces=(ref, ref),
        )

