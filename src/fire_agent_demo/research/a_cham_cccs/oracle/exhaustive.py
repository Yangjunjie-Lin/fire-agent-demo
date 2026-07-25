"""Brute-force oracle directly interpreting source contexts and concrete certificates."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from ..certificate.features import (
    DEFAULT_FEATURE_PROGRAM,
    CertificateFeatureProgram,
    extract_certificate_features,
)
from ..certificate.grammar import ConcreteCertificate
from ..certificate.transitions import (
    CertificateTransitionRule,
    apply_concrete_rule,
    concrete_rule_applicable,
)
from ..context.strategies import SourceConfiguration, source_successors
from ..context.syntax import ContextProgram
from ..context.type_system import check_context_program, initial_resource_state
from ..contracts import EdgeKey
from ..errors import OpenProductError
from ..open_product.model import (
    ContextStateKey,
    OpenProductState,
    OpenProductTransition,
)


@dataclass(frozen=True, slots=True)
class OracleConfiguration:
    source: SourceConfiguration
    certificate: ConcreteCertificate


@dataclass(frozen=True, slots=True)
class OracleResult:
    concrete_states: frozenset[OracleConfiguration]
    projected_states: frozenset[OpenProductState]
    projected_transitions: frozenset[OpenProductTransition]


class ExhaustiveGlobalOracle:
    """No call path to compiler, BuildGCSI, factor joins, or release fixed points."""

    def __init__(
        self,
        *,
        programs: tuple[ContextProgram, ...],
        initial_certificate: ConcreteCertificate,
        rules: tuple[CertificateTransitionRule, ...],
        feature_program: CertificateFeatureProgram = DEFAULT_FEATURE_PROGRAM,
    ) -> None:
        self.programs = programs
        self.initial_certificate = initial_certificate
        self.rules = rules
        self.feature_program = feature_program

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
        projected_edges = set()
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
                source_projection = self._project(configuration)
                target_projection = self._project(target)
                projected_edges.add(
                    OpenProductTransition(
                        source=source_projection,
                        target=target_projection,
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
            projected_states=frozenset(self._project(item) for item in concrete_states),
            projected_transitions=frozenset(projected_edges),
        )

    def _project(self, configuration: OracleConfiguration) -> OpenProductState:
        return OpenProductState(
            context_state=ContextStateKey(
                configuration.source.context_id, configuration.source.control_state
            ),
            resource_state=configuration.source.resources,
            certificate_class=extract_certificate_features(
                configuration.certificate, self.feature_program
            ),
        )


__all__ = ["ExhaustiveGlobalOracle", "OracleConfiguration", "OracleResult"]

