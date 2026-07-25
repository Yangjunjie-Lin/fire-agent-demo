"""Compare CART equivalence with the independent bounded source-context oracle."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from ..certificate.transitions import CertificateTransitionRule
from ..context.syntax import ContextProgram
from ..open_product.model import OpenProductState
from ..oracle.exhaustive import OracleConfiguration
from ..oracle.observation_projection import (
    PublicObservationSignature,
    project_concrete_configuration,
)
from ..oracle.reference_projection import project_reference_state
from .abstraction import alpha_gcsi
from .cart import cart_equivalence
from .context_generator import SourceTestingContext
from .contracts import CARTResult, GCSI, RFEC
from .distinguishing import realise_distinguishing_context
from .testing import ContextEquivalenceResult, bounded_source_context_equivalence


@dataclass(frozen=True, slots=True)
class CARTContextMismatch:
    state_pair: tuple[OpenProductState, OpenProductState]
    cart_result: bool
    context_testing_result: bool
    distinguishing_context: str | None
    distinguishing_trace: object | None
    owner_sequence: tuple[str, ...]
    resource_usage: tuple[tuple[str, ...], tuple[str, ...]]
    first_divergent_observation: object | None


@dataclass(frozen=True, slots=True)
class CARTContextAgreement:
    state_pair_count: int
    cart_equivalent_pair_count: int
    context_equivalent_pair_count: int
    agreement: bool
    mismatch_count: int
    mismatches: tuple[CARTContextMismatch, ...]
    cart: CARTResult
    source_realised_witness_count: int
    arena_only_witness_count: int


def _configuration_map(
    configurations: frozenset[OracleConfiguration],
) -> dict[PublicObservationSignature, tuple[OracleConfiguration, ...]]:
    groups: dict[PublicObservationSignature, list[OracleConfiguration]] = defaultdict(list)
    for configuration in configurations:
        groups[project_concrete_configuration(configuration)].append(configuration)
    return {key: tuple(sorted(value, key=repr)) for key, value in groups.items()}


def check_cart_context_agreement(
    *,
    rfec: RFEC,
    gcsi: GCSI,
    concrete_configurations: frozenset[OracleConfiguration],
    contexts: tuple[SourceTestingContext, ...],
    programs: tuple[ContextProgram, ...],
    rules: tuple[CertificateTransitionRule, ...],
) -> CARTContextAgreement:
    """Check every bounded RFEC pair without feeding results back into GCSI."""

    cart = cart_equivalence(gcsi)
    configurations = _configuration_map(concrete_configurations)
    states = tuple(sorted(rfec.states, key=repr))
    mismatches = []
    cart_count = 0
    context_count = 0
    realised = 0
    arena_only = 0
    for left in states:
        for right in states:
            left_class = alpha_gcsi(left, gcsi.spec)
            right_class = alpha_gcsi(right, gcsi.spec)
            cart_value = cart.is_equivalent(left_class, right_class)
            cart_count += int(cart_value)
            left_concrete = configurations.get(project_reference_state(left.open_state), ())
            right_concrete = configurations.get(project_reference_state(right.open_state), ())
            if not left_concrete or not right_concrete:
                result = ContextEquivalenceResult(False, None, None, None)
            else:
                result = bounded_source_context_equivalence(
                    left_concrete[0],
                    right_concrete[0],
                    contexts,
                    programs=programs,
                    rules=rules,
                )
            context_count += int(result.equivalent)
            if cart_value == result.equivalent:
                continue
            matching_witness = next(
                (
                    witness
                    for witness in cart.distinguishing_witnesses
                    if witness.source_state == left_class and witness.replacement_state == right_class
                ),
                None,
            )
            status = None
            if matching_witness is not None:
                realisation = realise_distinguishing_context(matching_witness, result)
                status = realisation.status
                realised += int(status == "SOURCE_REALISED_WITNESS")
                arena_only += int(status == "ARENA_ONLY_WITNESS")
            context = result.distinguishing_context
            mismatches.append(
                CARTContextMismatch(
                    state_pair=(left.open_state, right.open_state),
                    cart_result=cart_value,
                    context_testing_result=result.equivalent,
                    distinguishing_context=context.context_id if context else None,
                    distinguishing_trace=result.left_trace or result.right_trace,
                    owner_sequence=tuple(item.value for item in context.owner_sequence) if context else (),
                    resource_usage=(
                        left.public_observation.disclosed_ports,
                        right.public_observation.disclosed_ports,
                    ),
                    first_divergent_observation=(
                        (result.left_trace or result.right_trace).records[0].public_observation
                        if (result.left_trace or result.right_trace)
                        else status
                    ),
                )
            )
    return CARTContextAgreement(
        state_pair_count=len(states) ** 2,
        cart_equivalent_pair_count=cart_count,
        context_equivalent_pair_count=context_count,
        agreement=not mismatches,
        mismatch_count=len(mismatches),
        mismatches=tuple(mismatches),
        cart=cart,
        source_realised_witness_count=realised,
        arena_only_witness_count=arena_only,
    )


CheckCARTContextAgreement = check_cart_context_agreement

__all__ = [
    "CARTContextAgreement",
    "CARTContextMismatch",
    "CheckCARTContextAgreement",
    "check_cart_context_agreement",
]
