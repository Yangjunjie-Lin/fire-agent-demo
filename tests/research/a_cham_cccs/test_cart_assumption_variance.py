from fire_agent_demo.research.a_cham_cccs.behavioural.cart import owner_menu_compatible
from fire_agent_demo.research.a_cham_cccs.enums import Owner


def test_environment_assumptions_are_contravariant():
    old = frozenset({"legal-A"})
    replacement = frozenset({"legal-A", "legal-B"})
    assert owner_menu_compatible(Owner.ENVIRONMENT_ASSUMPTION, old, replacement)
    assert not owner_menu_compatible(Owner.ENVIRONMENT_ASSUMPTION, replacement, old)
    assert not owner_menu_compatible(Owner.POLICY, old, replacement)
