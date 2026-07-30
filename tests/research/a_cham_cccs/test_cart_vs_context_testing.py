from fire_agent_demo.research.a_cham_cccs.behavioural.context_generator import generate_source_contexts
from fire_agent_demo.research.a_cham_cccs.behavioural.differential import check_cart_context_agreement

from .batch2_helpers import batch2_pipeline


def test_cart_and_independent_bounded_source_context_testing_agree():
    instance, rfec, gcsi, oracle = batch2_pipeline("uncontrollable_branching")
    report = check_cart_context_agreement(
        rfec=rfec,
        gcsi=gcsi,
        concrete_configurations=oracle.concrete_states,
        contexts=generate_source_contexts(),
        programs=instance.programs,
        rules=instance.rules,
    )
    assert report.agreement, report.mismatches
    assert report.mismatch_count == 0
    assert report.cart_equivalent_pair_count == report.context_equivalent_pair_count
