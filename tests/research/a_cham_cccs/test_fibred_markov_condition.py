from fire_agent_demo.research.a_cham_cccs.behavioural.abstraction import build_gcsi
from fire_agent_demo.research.a_cham_cccs.behavioural.contracts import GCSIAbstractionSpec
from fire_agent_demo.research.a_cham_cccs.behavioural.gcsi import check_fibred_markov_condition

from .batch2_helpers import batch2_pipeline


def test_fibred_markov_reports_coarse_separator_counterexample_without_refining():
    _, rfec, _, _ = batch2_pipeline()
    coarse = GCSIAbstractionSpec((), (), (), (), (), "intentionally-coarse")
    gcsi = build_gcsi(rfec, coarse)
    result = check_fibred_markov_condition(gcsi, rfec)
    assert not result.valid
    counterexample = result.counterexamples[0]
    assert counterexample.gcsi_state in gcsi.states
    assert counterexample.enabledness_1 != counterexample.enabledness_2 or (
        counterexample.target_class_1 != counterexample.target_class_2
    )


def test_default_gcsi_satisfies_fibred_markov_on_accepted_generated_fragment():
    _, rfec, gcsi, _ = batch2_pipeline("quiescence")
    assert check_fibred_markov_condition(gcsi, rfec).valid
