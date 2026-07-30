from fire_agent_demo.research.a_cham_cccs.behavioural.cart import cart_equivalence

from .batch2_helpers import batch2_pipeline


def test_quiescence_is_an_explicit_public_distinction():
    _, rfec, gcsi, _ = batch2_pipeline("quiescence")
    result = cart_equivalence(gcsi)
    quiescent = next(item for item in rfec.states if item.quiescent)
    non_quiescent = next(item for item in rfec.states if not item.quiescent)
    mapping = {representative: state for state, fibre in gcsi.fibres.items() for representative in fibre}
    assert not result.is_equivalent(mapping[quiescent], mapping[non_quiescent])
