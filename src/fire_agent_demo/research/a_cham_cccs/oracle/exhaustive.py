"""Brute-force oracle directly interpreting source contexts and concrete certificates."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from ..certificate.grammar import ConcreteCertificate
from ..certificate.transitions import (
    CertificateTransitionRule,
    apply_concrete_rule,
    concrete_rule_applicable,
)
from ..context.strategies import SourceConfiguration, source_successors
from ..context.syntax import ContextProgram
from ..context.type_system import check_context_program, initial_resource_state
from ..contracts import EdgeKey, MovePayload
from ..errors import OpenProductError


@dataclass(frozen=True, slots=True)
class OracleConfiguration:
    source: SourceConfiguration
    certificate: ConcreteCertificate


@dataclass(frozen=True, slots=True)
class ConcreteTransition:
    source: OracleConfiguration
    target: OracleConfiguration
    edge_key: EdgeKey
    payload: MovePayload
    context_transition_id: str
    certificate_rule_id: str


@dataclass(frozen=True, slots=True)
class OracleResult:
    concrete_states: frozenset[OracleConfiguration]
    concrete_transitions: frozenset[ConcreteTransition]


class ExhaustiveGlobalOracle:
    """No call path to compiler, BuildGCSI, factor joins, or release fixed points."""

    def __init__(
        self,
        *,
        programs: tuple[ContextProgram, ...],
        initial_certificate: ConcreteCertificate,
        rules: tuple[CertificateTransitionRule, ...],
    ) -> None:
        self.programs = programs
        self.initial_certificate = initial_certificate
        self.rules = rules

    def run(self) -> OracleResult:
        for program in self.programs:
            check_context_program(program)
        program_map = {item.context_id: item for item in self.programs}
        if len(program_map) != len(self.programs):
            raise OpenProductError("oracle context IDs must be unique")
        rules: dict[EdgeKey, CertificateTransitionRule] = {}
        for rule in self.rules:
            if rule.edge_key in rules:
                raise OpenProductError("oracle certificate rules must have unique EdgeKey")
            rules[rule.edge_key] = rule
        initial = {
            OracleConfiguration(
                source=SourceConfiguration(
                    program.context_id,
                    program.initial_state,
                    initial_resource_state(program),
                ),
                certificate=self.initial_certificate,
            )
            for program in self.programs
        }
        queue = deque(initial)
        concrete_states = set(initial)
        concrete_edges = set()
        while queue:
            configuration = queue.popleft()
            program = program_map[configuration.source.context_id]
            for source_step in source_successors(program, configuration.source):
                transition = source_step.transition
                edge_key = EdgeKey(
                    owner=transition.owner,
                    phase=transition.phase,
                    move_schema=transition.move_kind,
                    outcome_class=transition.outcome_class,
                    public_observation=transition.public_observation,
                    normative_effect_type=transition.normative_effect_type,
                    target_type=transition.target_type,
                )
                rule = rules.get(edge_key)
                if rule is None:
                    raise OpenProductError(
                        f"oracle source edge has no certificate rule: {transition.transition_id}"
                    )
                if not concrete_rule_applicable(
                    configuration.certificate, rule, transition.payload
                ):
                    continue
                target_certificate = apply_concrete_rule(
                    configuration.certificate, rule, transition.payload
                )
                target = OracleConfiguration(source_step.target, target_certificate)
                concrete_edges.add(
                    ConcreteTransition(
                        source=configuration,
                        target=target,
                        edge_key=edge_key,
                        payload=transition.payload,
                        context_transition_id=transition.transition_id,
                        certificate_rule_id=rule.rule_id,
                    )
                )
                if target not in concrete_states:
                    concrete_states.add(target)
                    queue.append(target)
        return OracleResult(
            concrete_states=frozenset(concrete_states),
            concrete_transitions=frozenset(concrete_edges),
        )


def concrete_successors(
    *,
    program_map: dict[str, ContextProgram],
    rule_map: dict[EdgeKey, CertificateTransitionRule],
    configuration: OracleConfiguration,
) -> tuple[ConcreteTransition, ...]:
    """One direct concrete-source step, shared by the contextual oracle only."""

    program = program_map[configuration.source.context_id]
    edges = []
    for source_step in source_successors(program, configuration.source):
        transition = source_step.transition
        edge_key = EdgeKey(
            owner=transition.owner,
            phase=transition.phase,
            move_schema=transition.move_kind,
            outcome_class=transition.outcome_class,
            public_observation=transition.public_observation,
            normative_effect_type=transition.normative_effect_type,
            target_type=transition.target_type,
        )
        rule = rule_map.get(edge_key)
        if rule is None or not concrete_rule_applicable(
            configuration.certificate, rule, transition.payload
        ):
            continue
        target = OracleConfiguration(
            source=source_step.target,
            certificate=apply_concrete_rule(configuration.certificate, rule, transition.payload),
        )
        edges.append(
            ConcreteTransition(
                source=configuration,
                target=target,
                edge_key=edge_key,
                payload=transition.payload,
                context_transition_id=transition.transition_id,
                certificate_rule_id=rule.rule_id,
            )
        )
    return tuple(sorted(edges, key=lambda item: (item.context_transition_id, repr(item.target))))


__all__ = [
    "ConcreteTransition",
    "concrete_successors",
    "ExhaustiveGlobalOracle",
    "OracleConfiguration",
    "OracleResult",
]
