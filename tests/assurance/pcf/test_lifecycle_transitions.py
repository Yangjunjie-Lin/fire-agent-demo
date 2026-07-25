import pytest

from fire_agent_demo.runtime.assurance.pcf import (
    CommitmentLifecycle,
    PCFLifecycleError,
    can_transition,
    transition_commitment,
)

from .conftest import make_commitment


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("MUTABLE", "BOUND"),
        ("BOUND", "CONSUMED"),
        ("BOUND", "DISCHARGED"),
        ("CONSUMED", "DISCHARGED"),
    ],
)
def test_all_legal_transitions_are_in_closed_table(source, target):
    assert can_transition(source, target)


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("CONSUMED", "MUTABLE"), ("CONSUMED", "BOUND"),
        ("DISCHARGED", "MUTABLE"), ("DISCHARGED", "BOUND"),
        ("DISCHARGED", "CONSUMED"), ("BOUND", "MUTABLE"),
    ],
)
def test_illegal_reverse_transitions_fail_closed(source, target):
    if source == "CONSUMED":
        commitment = make_commitment(
            lifecycle=source, bound_fields=(), consumed_fields=("support_binding",),
            future_readable_fields=("support_binding",),
        )
    elif source == "DISCHARGED":
        commitment = make_commitment(
            lifecycle=source, bound_fields=(), discharged_fields=("support_binding",),
            future_readable_fields=(),
        )
    else:
        commitment = make_commitment(lifecycle=source)
    with pytest.raises(PCFLifecycleError):
        transition_commitment(commitment, target)


def test_consumed_cannot_silently_rebind_and_discharged_cannot_restore():
    consumed = transition_commitment(
        make_commitment(), CommitmentLifecycle.CONSUMED,
        consumed_fields=("support_binding",),
    )
    assert "support_binding" in consumed.consumed_fields
    with pytest.raises(PCFLifecycleError):
        transition_commitment(consumed, CommitmentLifecycle.BOUND)
    discharged = transition_commitment(
        consumed, CommitmentLifecycle.DISCHARGED,
        discharged_fields=("support_binding",),
    )
    with pytest.raises(PCFLifecycleError):
        transition_commitment(discharged, CommitmentLifecycle.MUTABLE)
