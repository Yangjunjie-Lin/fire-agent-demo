"""Bounded contextual testing over independently generated source contexts."""

from __future__ import annotations

from dataclasses import dataclass, fields

from ..certificate.transitions import CertificateTransitionRule
from ..context.syntax import ContextProgram
from ..contracts import EdgeKey
from .context_generator import SourceTestingContext
from ..oracle.contextual import (
    ConcreteObservationTrace,
    ConcretePublicMove,
    concrete_successors,
    trace_record,
)
from ..oracle.exhaustive import OracleConfiguration
from ..oracle.observation_projection import project_concrete_configuration


@dataclass(frozen=True, slots=True)
class TestObservationTrace:
    """A public trace record with menu, request, observations and terminal data."""

    records: tuple[ConcreteObservationTrace, ...]


@dataclass(frozen=True, slots=True)
class ContextEquivalenceResult:
    equivalent: bool
    distinguishing_context: SourceTestingContext | None
    left_trace: TestObservationTrace | None
    right_trace: TestObservationTrace | None


@dataclass(frozen=True, slots=True)
class SourceContextMatrix:
    state_count: int
    state_pair_count: int
    equivalent_pairs: frozenset[tuple[object, object]]
    first_distinguishers: tuple[ContextEquivalenceResult, ...]


def _first_trace(values: frozenset[TestObservationTrace]) -> TestObservationTrace | None:
    return min(values, key=repr) if values else None


def _maps(
    programs: tuple[ContextProgram, ...], rules: tuple[CertificateTransitionRule, ...]
) -> tuple[dict[str, ContextProgram], dict[EdgeKey, CertificateTransitionRule]]:
    return (
        {program.context_id: program for program in programs},
        {rule.edge_key: rule for rule in rules},
    )


def observe_source_context(
    context: SourceTestingContext,
    configuration: OracleConfiguration,
    *,
    programs: tuple[ContextProgram, ...],
    rules: tuple[CertificateTransitionRule, ...],
) -> frozenset[TestObservationTrace]:
    """Execute a source-syntax test context directly against a concrete state."""

    program_map, rule_map = _maps(programs, rules)
    traces: set[TestObservationTrace] = set()

    def visit(
        current: OracleConfiguration, position: int, prefix: tuple[ConcreteObservationTrace, ...]
    ) -> None:
        edges = concrete_successors(
            program_map=program_map, rule_map=rule_map, configuration=current
        )
        if position >= context.max_trace_depth or position >= len(context.owner_sequence):
            traces.add(TestObservationTrace((*prefix, trace_record(current, edges, None))))
            return
        owner = context.owner_sequence[position]
        accepted = tuple(
            edge
            for edge in edges
            if edge.edge_key.owner is owner
            and set(field.name for field in fields(edge.payload) if getattr(edge.payload, field.name) is not None)
            <= set(context.allowed_public_ports)
        )
        if not accepted:
            traces.add(TestObservationTrace((*prefix, trace_record(current, edges, None))))
            return
        for edge in accepted:
            move = ConcretePublicMove(
                edge.edge_key,
                tuple(
                    field.name
                    for field in fields(edge.payload)
                    if getattr(edge.payload, field.name) is not None
                ),
                tuple(
                    sorted(
                        item.kind.value
                        for item in edge.source.source.resources
                        if item.available
                    )
                ),
            )
            visit(edge.target, position + 1, (*prefix, trace_record(current, edges, move)))

    visit(configuration, 0, ())
    return frozenset(traces)


def bounded_source_context_equivalence(
    left: OracleConfiguration,
    right: OracleConfiguration,
    contexts: tuple[SourceTestingContext, ...],
    *,
    programs: tuple[ContextProgram, ...],
    rules: tuple[CertificateTransitionRule, ...],
) -> ContextEquivalenceResult:
    for context in contexts:
        left_traces = observe_source_context(context, left, programs=programs, rules=rules)
        right_traces = observe_source_context(context, right, programs=programs, rules=rules)
        if left_traces != right_traces:
            return ContextEquivalenceResult(
                equivalent=False,
                distinguishing_context=context,
                left_trace=_first_trace(left_traces - right_traces),
                right_trace=_first_trace(right_traces - left_traces),
            )
    return ContextEquivalenceResult(True, None, None, None)


def source_context_equivalence_matrix(
    configurations: frozenset[OracleConfiguration],
    contexts: tuple[SourceTestingContext, ...],
    *,
    programs: tuple[ContextProgram, ...],
    rules: tuple[CertificateTransitionRule, ...],
) -> SourceContextMatrix:
    """Exhaustively compare concrete source states using source contexts only."""

    ordered = tuple(sorted(configurations, key=repr))
    equivalent = set()
    distinguishers = []
    observations = {
        (context.context_id, configuration): observe_source_context(
            context, configuration, programs=programs, rules=rules
        )
        for context in contexts
        for configuration in ordered
    }
    for left in ordered:
        for right in ordered:
            result = ContextEquivalenceResult(True, None, None, None)
            for context in contexts:
                left_traces = observations[(context.context_id, left)]
                right_traces = observations[(context.context_id, right)]
                if left_traces == right_traces:
                    continue
                result = ContextEquivalenceResult(
                    False,
                    context,
                    _first_trace(left_traces - right_traces),
                    _first_trace(right_traces - left_traces),
                )
                break
            if result.equivalent:
                equivalent.add(
                    (project_concrete_configuration(left), project_concrete_configuration(right))
                )
            else:
                distinguishers.append(result)
    return SourceContextMatrix(
        state_count=len(ordered),
        state_pair_count=len(ordered) ** 2,
        equivalent_pairs=frozenset(equivalent),
        first_distinguishers=tuple(distinguishers),
    )


__all__ = [
    "ContextEquivalenceResult",
    "SourceContextMatrix",
    "TestObservationTrace",
    "bounded_source_context_equivalence",
    "observe_source_context",
    "source_context_equivalence_matrix",
]
