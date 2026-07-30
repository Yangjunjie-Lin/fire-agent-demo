from fire_agent_demo.research.a_cham_cccs.behavioural.rfec import build_rfec

from .batch2_helpers import batch2_pipeline


def test_rfec_retains_owner_menu_observation_and_stable_edge_keys():
    _, rfec, _, _ = batch2_pipeline("same_label_different_edge_key")
    same_label = [edge for edge in rfec.transitions if edge.step.edge_key.public_observation == "same-public-label"]
    assert len(same_label) == 2
    assert len({item.step.edge_key for item in same_label}) == 2
    assert all(item.step.owner == item.step.edge_key.owner for item in rfec.transitions)
    assert build_rfec
