from __future__ import annotations

from types import SimpleNamespace

from fire_agent_demo.runtime.assurance.a_cham import (
    assert_no_stale_plan_persistence,
    check_no_stale_plan_persistence,
)


def test_critical_assurance_loss_forces_release_false():
    invalidation = SimpleNamespace(
        critical_assurance_lost=True,
        hard_block_detected=False,
        invalidated_obligation_ids=(),
        unknown_obligation_ids=(),
        conflicted_obligation_ids=(),
    )
    check = check_no_stale_plan_persistence(
        "PRE_FINAL_GATE",
        invalidation_result=invalidation,
        release_requested=True,
    )
    assert check.release_eligible is False
    assert check.satisfied
    assert_no_stale_plan_persistence(check)


def test_retained_assurance_does_not_change_release_request():
    invalidation = SimpleNamespace(
        critical_assurance_lost=False,
        hard_block_detected=False,
        invalidated_obligation_ids=(),
        unknown_obligation_ids=(),
        conflicted_obligation_ids=(),
    )
    check = check_no_stale_plan_persistence(
        "NO_OP", invalidation_result=invalidation, release_requested=True
    )
    assert check.release_eligible
    assert check.satisfied
