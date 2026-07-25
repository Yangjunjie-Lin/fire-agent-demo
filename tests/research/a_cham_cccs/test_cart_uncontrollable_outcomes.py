from fire_agent_demo.research.a_cham_cccs.behavioural.cart import owner_menu_compatible
from fire_agent_demo.research.a_cham_cccs.enums import Owner


def test_uncontrollable_outcomes_are_never_silently_dropped():
    legal = frozenset({"outcome-A", "outcome-B"})
    missing = frozenset({"outcome-A"})
    assert not owner_menu_compatible(Owner.UNCONTROLLABLE_OUTCOME, legal, missing)
    assert owner_menu_compatible(Owner.UNCONTROLLABLE_OUTCOME, missing, legal)
