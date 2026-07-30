from fire_agent_demo.research.a_cham_cccs.behavioural.abstraction import alpha_gcsi, build_gcsi

from .batch2_helpers import batch2_pipeline


def test_declared_gcsi_has_nonempty_reachable_fibres_without_cart_input():
    _, rfec, gcsi, _ = batch2_pipeline()
    rebuilt = build_gcsi(rfec, gcsi.spec)
    assert rebuilt.states == gcsi.states
    assert all(rebuilt.fibres[state] for state in rebuilt.states)
    assert {alpha_gcsi(state, gcsi.spec) for state in rfec.states} == gcsi.states
