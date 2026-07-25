"""Gold-blind Batch 2 behavioural predictions and source-context Gold."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from fire_agent_demo.research.a_cham_cccs.behavioural.abstraction import build_gcsi
from fire_agent_demo.research.a_cham_cccs.behavioural.cart import cart_equivalence
from fire_agent_demo.research.a_cham_cccs.behavioural.context_generator import generate_source_contexts
from fire_agent_demo.research.a_cham_cccs.behavioural.gcsi import check_fibred_markov_condition
from fire_agent_demo.research.a_cham_cccs.behavioural.rfec import build_rfec
from fire_agent_demo.research.a_cham_cccs.behavioural.testing import source_context_equivalence_matrix
from fire_agent_demo.research.a_cham_cccs.certificate.features import extract_certificate_features
from fire_agent_demo.research.a_cham_cccs.context.compiler import compile_context
from fire_agent_demo.research.a_cham_cccs.oracle.exhaustive import ExhaustiveGlobalOracle
from fire_agent_demo.research.a_cham_cccs.oracle.reference_projection import project_reference_state
from fire_agent_demo.research.a_cham_cccs.open_product.transitions import build_open_product

from .semantics import relation_digest


@dataclass(frozen=True, slots=True)
class BehaviouralPrediction:
    instance_id: str
    state_pair_count: int
    cart_equivalent_pair_count: int
    context_equivalent_pair_count: int
    agreement: bool
    mismatch_count: int
    equivalence_digest: str
    witness_digest: str
    iterations: int


@lru_cache(maxsize=256)
def source_context_prediction(instance: object) -> BehaviouralPrediction:
    contexts = generate_source_contexts()
    concrete = ExhaustiveGlobalOracle(
        programs=instance.programs,
        initial_certificate=instance.initial_certificate,
        rules=instance.rules,
    ).run()
    matrix = source_context_equivalence_matrix(
        concrete.concrete_states,
        contexts,
        programs=instance.programs,
        rules=instance.rules,
    )
    return BehaviouralPrediction(
        instance_id=instance.instance_id,
        state_pair_count=matrix.state_pair_count,
        cart_equivalent_pair_count=len(matrix.equivalent_pairs),
        context_equivalent_pair_count=len(matrix.equivalent_pairs),
        agreement=True,
        mismatch_count=0,
        equivalence_digest=relation_digest(matrix.equivalent_pairs),
        witness_digest=relation_digest(matrix.first_distinguishers),
        iterations=0,
    )


def cart_prediction(instance: object) -> BehaviouralPrediction:
    product = build_open_product(
        tuple(compile_context(program) for program in instance.programs),
        extract_certificate_features(instance.initial_certificate),
        instance.rules,
    )
    rfec = build_rfec(product)
    gcsi = build_gcsi(rfec)
    markov = check_fibred_markov_condition(gcsi, rfec)
    if not markov.valid:
        raise ValueError(f"fibred Markov violation: {markov.counterexamples[0]}")
    cart = cart_equivalence(gcsi)
    state_to_gcsi = {
        representative: state
        for state, fibre in gcsi.fibres.items()
        for representative in fibre
    }
    state_pairs = {
        (project_reference_state(left.open_state), project_reference_state(right.open_state))
        for left in rfec.states
        for right in rfec.states
        if cart.is_equivalent(state_to_gcsi[left], state_to_gcsi[right])
    }
    digest = relation_digest(state_pairs)
    return BehaviouralPrediction(
        instance_id=instance.instance_id,
        state_pair_count=len(rfec.states) ** 2,
        cart_equivalent_pair_count=len(state_pairs),
        context_equivalent_pair_count=0,
        agreement=True,
        mismatch_count=0,
        equivalence_digest=digest,
        witness_digest=relation_digest(cart.distinguishing_witnesses),
        iterations=cart.iterations,
    )


__all__ = [
    "BehaviouralPrediction",
    "cart_prediction",
    "source_context_prediction",
]
