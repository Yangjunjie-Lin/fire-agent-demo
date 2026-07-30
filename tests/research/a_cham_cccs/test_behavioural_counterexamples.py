from fire_agent_demo.research.a_cham_cccs.behavioural.totalisation import (
    TotalisationKind,
    totalise_requested_move,
)
from fire_agent_demo.research.a_cham_cccs.enums import Owner

from .batch2_helpers import batch2_pipeline


def test_same_public_label_keeps_different_edge_keys_and_context_continuity():
    _, rfec, _, _ = batch2_pipeline("same_label_different_edge_key")
    labelled = [item for item in rfec.transitions if item.step.edge_key.public_observation == "same-public-label"]
    assert len({item.step.edge_key for item in labelled}) == 2
    assert all(item.source.open_state.context_state.context_id == item.target.open_state.context_state.context_id for item in rfec.transitions)


def test_invalid_environment_input_is_not_relabelled_as_system_failure():
    _, rfec, _, _ = batch2_pipeline()
    menu = next(iter(rfec.initial_states)).public_menu
    result = totalise_requested_move(menu, Owner.ENVIRONMENT_ASSUMPTION, None)
    assert result is not None
    assert result.kind is TotalisationKind.ASSUMPTION_VIOLATION
