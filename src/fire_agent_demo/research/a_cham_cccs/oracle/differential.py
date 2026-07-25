"""Cross-check the reference quotient construction against the concrete oracle."""

from __future__ import annotations

from dataclasses import dataclass

from ..certificate.features import (
    DEFAULT_FEATURE_PROGRAM,
    CertificateFeatureProgram,
    extract_certificate_features,
)
from ..certificate.grammar import ConcreteCertificate
from ..certificate.transitions import CertificateTransitionRule
from ..context.compiler import compile_context
from ..context.syntax import ContextProgram
from ..open_product.reachability import reachable_transitions, universal_reachability
from ..open_product.transitions import build_open_product
from .exhaustive import ExhaustiveGlobalOracle


@dataclass(frozen=True, slots=True)
class DifferentialReport:
    reference_state_count: int
    oracle_state_count: int
    reference_transition_count: int
    oracle_transition_count: int
    missing_states: int
    extra_states: int
    missing_transitions: int
    extra_transitions: int

    @property
    def exact(self) -> bool:
        return not (
            self.missing_states
            or self.extra_states
            or self.missing_transitions
            or self.extra_transitions
        )


def compare_reference_to_oracle(
    *,
    programs: tuple[ContextProgram, ...],
    initial_certificate: ConcreteCertificate,
    rules: tuple[CertificateTransitionRule, ...],
    feature_program: CertificateFeatureProgram = DEFAULT_FEATURE_PROGRAM,
) -> DifferentialReport:
    arenas = tuple(compile_context(item) for item in programs)
    initial_feature = extract_certificate_features(initial_certificate, feature_program)
    product = build_open_product(arenas, initial_feature, rules)
    reference_states = universal_reachability(product)
    reference_edges = reachable_transitions(product)
    oracle = ExhaustiveGlobalOracle(
        programs=programs,
        initial_certificate=initial_certificate,
        rules=rules,
        feature_program=feature_program,
    ).run()
    return DifferentialReport(
        reference_state_count=len(reference_states),
        oracle_state_count=len(oracle.projected_states),
        reference_transition_count=len(reference_edges),
        oracle_transition_count=len(oracle.projected_transitions),
        missing_states=len(oracle.projected_states - reference_states),
        extra_states=len(reference_states - oracle.projected_states),
        missing_transitions=len(oracle.projected_transitions - reference_edges),
        extra_transitions=len(reference_edges - oracle.projected_transitions),
    )


__all__ = ["DifferentialReport", "compare_reference_to_oracle"]
