from fire_agent_demo.research.a_cham_cccs.behavioural.cart import cart_equivalence
from fire_agent_demo.research.a_cham_cccs.behavioural.context_generator import generate_source_contexts
from fire_agent_demo.research.a_cham_cccs.behavioural.distinguishing import realise_distinguishing_context
from fire_agent_demo.research.a_cham_cccs.behavioural.testing import bounded_source_context_equivalence

from .batch2_helpers import batch2_pipeline


def test_only_concrete_source_test_divergence_marks_witness_source_realised():
    instance, _, gcsi, oracle = batch2_pipeline()
    cart = cart_equivalence(gcsi)
    witness = cart.distinguishing_witnesses[0]
    left, right = tuple(sorted(oracle.concrete_states, key=repr))[:2]
    result = bounded_source_context_equivalence(
        left,
        right,
        generate_source_contexts(),
        programs=instance.programs,
        rules=instance.rules,
    )
    realised = realise_distinguishing_context(witness, result)
    assert realised.status in {"SOURCE_REALISED_WITNESS", "ARENA_ONLY_WITNESS"}
    if result.equivalent:
        assert realised.status == "ARENA_ONLY_WITNESS"
    else:
        assert realised.status == "SOURCE_REALISED_WITNESS"
