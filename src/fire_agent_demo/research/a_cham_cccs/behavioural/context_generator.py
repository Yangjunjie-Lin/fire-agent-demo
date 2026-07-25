"""Frozen generator of well-typed L_Ctx^FRPC source testing contexts."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from ..context.syntax import ContextControlState, ContextProgram, ContextTransition
from ..context.type_system import check_context_program
from ..enums import MoveKind, Owner


@dataclass(frozen=True, slots=True)
class SourceContextBound:
    max_control_states: int = 4
    max_memory_states: int = 4
    max_resources: int = 0
    max_branching: int = 1
    max_trace_depth: int = 3
    allowed_public_ports: tuple[str, ...] = (
        "authority_token",
        "evidence_receipt",
        "reservation_handle",
        "proof_port",
        "snapshot_capability",
        "audit_anchor",
    )
    allowed_owner_sequence: tuple[Owner, ...] = tuple(Owner)


@dataclass(frozen=True, slots=True)
class SourceTestingContext:
    context_id: str
    program: ContextProgram
    owner_sequence: tuple[Owner, ...]
    max_trace_depth: int
    allowed_public_ports: tuple[str, ...]


_MOVE_FOR_OWNER = {
    Owner.POLICY: MoveKind.PUBLIC_POLICY_REQUEST,
    Owner.ENVIRONMENT_ASSUMPTION: MoveKind.LEGAL_ENVIRONMENT_INPUT,
    Owner.UNCONTROLLABLE_OUTCOME: MoveKind.UNCONTROLLABLE_OUTCOME,
    Owner.SYSTEM: MoveKind.REPAIR,
}


def _context_for_sequence(
    index: int, sequence: tuple[Owner, ...], bound: SourceContextBound
) -> SourceTestingContext:
    states = tuple(ContextControlState(f"q{item}", terminal=item == len(sequence)) for item in range(len(sequence) + 1))
    transitions = tuple(
        ContextTransition(
            transition_id=f"observe-{index}-{position}",
            source_state=f"q{position}",
            target_state=f"q{position + 1}",
            owner=owner,
            move_kind=_MOVE_FOR_OWNER[owner],
            phase="SOURCE_TEST",
            outcome_class="OBSERVED",
            public_observation=f"source-test:{owner.value}:{position}",
            normative_effect_type="OBSERVE",
            target_type="PUBLIC",
        )
        for position, owner in enumerate(sequence)
    )
    program = ContextProgram(
        context_id=f"source-test-{index}",
        states=states,
        initial_state="q0",
        resources=(),
        transitions=transitions,
    )
    check_context_program(program)
    return SourceTestingContext(
        context_id=program.context_id,
        program=program,
        owner_sequence=sequence,
        max_trace_depth=min(bound.max_trace_depth, len(sequence)),
        allowed_public_ports=bound.allowed_public_ports,
    )


def generate_source_contexts(bound: SourceContextBound = SourceContextBound()) -> tuple[SourceTestingContext, ...]:
    """Enumerate a deterministic source-syntax basis before any GCSI/CART run."""

    if bound.max_control_states < 1 or bound.max_trace_depth < 0:
        raise ValueError("source context bound is invalid")
    max_depth = min(bound.max_trace_depth, bound.max_control_states - 1)
    contexts = []
    index = 0
    for length in range(1, max_depth + 1):
        for sequence in product(bound.allowed_owner_sequence, repeat=length):
            contexts.append(_context_for_sequence(index, tuple(sequence), bound))
            index += 1
    return tuple(contexts)


__all__ = ["SourceContextBound", "SourceTestingContext", "generate_source_contexts"]
