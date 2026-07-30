from fire_agent_demo.research.a_cham_cccs.behavioural.cart import cart_equivalence

from .batch2_helpers import batch2_pipeline


def test_cart_runs_greatest_fixed_point_and_records_removed_pair_reasons():
    _, _, gcsi, _ = batch2_pipeline()
    result = cart_equivalence(gcsi)
    assert result.iterations >= 1
    assert result.preorder_pairs
    assert result.removed_pairs
    assert all(item.reason for item in result.removed_pairs)
    assert all(item.witness.reason == item.reason for item in result.removed_pairs)
