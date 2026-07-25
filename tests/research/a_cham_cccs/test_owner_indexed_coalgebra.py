from fire_agent_demo.research.a_cham_cccs.behavioural.coalgebra import owner_indexed_steps
from fire_agent_demo.research.a_cham_cccs.enums import Owner

from .batch2_helpers import batch2_pipeline


def test_owner_indexed_coalgebra_does_not_flatten_owners():
    _, rfec, _, _ = batch2_pipeline()
    indexed = owner_indexed_steps(rfec)
    owners = {owner for outgoing in indexed.values() for owner in outgoing}
    assert owners == set(Owner)
    assert all(step.owner is owner for outgoing in indexed.values() for owner, steps in outgoing.items() for step in steps)
