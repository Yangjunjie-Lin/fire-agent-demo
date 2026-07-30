from fire_agent_demo.research.a_cham_cccs.context.compiler import compile_context
from fire_agent_demo.research.a_cham_cccs.context.strategies import execute_source_context
from fire_agent_demo.research.a_cham_cccs.context.syntax import (
    ContextControlState,
    ContextProgram,
    ContextTransition,
    ResourceDeclaration,
    ResourceRef,
)
from fire_agent_demo.research.a_cham_cccs.enums import MoveKind, Owner, ResourceKind


def _resource_program() -> ContextProgram:
    return ContextProgram(
        context_id="resource-context",
        states=(
            ContextControlState("ready"),
            ContextControlState("repaired"),
            ContextControlState("closed", terminal=True),
        ),
        initial_state="ready",
        resources=(
            ResourceDeclaration("authority", ResourceKind.AUTHORITY_TOKEN),
            ResourceDeclaration("handle", ResourceKind.RESERVATION_HANDLE),
        ),
        transitions=(
            ContextTransition(
                "repair",
                "ready",
                "repaired",
                Owner.SYSTEM,
                MoveKind.REPAIR,
                "RECOVERY",
                "SUCCESS",
                "repair-complete",
                "REPAIR_CERTIFICATE",
                "CERTIFICATE",
                consumes=(ResourceRef("authority", 0),),
                produces=(ResourceRef("authority", 1),),
            ),
            ContextTransition(
                "close",
                "repaired",
                "closed",
                Owner.SYSTEM,
                MoveKind.CLOSE,
                "RELEASE",
                "SUCCESS",
                "closed",
                "CLOSE_HANDLE",
                "TERMINAL",
                consumes=(ResourceRef("authority", 1), ResourceRef("handle", 0)),
            ),
        ),
    )


def test_source_execution_equals_compiled_arena_execution():
    program = _resource_program()
    source = execute_source_context(program)
    arena = compile_context(program)
    source_states = {
        (item.context_id, item.control_state, item.resources)
        for item in source.configurations
    }
    arena_states = {
        (item.context_id, item.control_state, item.resources) for item in arena.states
    }
    source_steps = {
        (
            item.transition.transition_id,
            item.source.control_state,
            item.source.resources,
            item.target.control_state,
            item.target.resources,
        )
        for item in source.steps
    }
    arena_steps = {
        (
            item.transition_id,
            item.source.control_state,
            item.source.resources,
            item.target.control_state,
            item.target.resources,
        )
        for item in arena.transitions
    }
    assert source_states == arena_states
    assert source_steps == arena_steps


def test_explicit_quiescence_is_a_resource_preserving_move():
    program = ContextProgram(
        context_id="quiescent",
        states=(ContextControlState("idle"),),
        initial_state="idle",
        resources=(),
        transitions=(
            ContextTransition(
                "wait",
                "idle",
                "idle",
                Owner.SYSTEM,
                MoveKind.QUIESCENCE,
                "IDLE",
                "STUTTER",
                "quiescent",
                "NO_CHANGE",
                "CONTEXT",
            ),
        ),
    )
    arena = compile_context(program)
    assert len(arena.states) == 1
    assert len(arena.transitions) == 1
    assert arena.transitions[0].source == arena.transitions[0].target

