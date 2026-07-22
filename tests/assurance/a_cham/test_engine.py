from __future__ import annotations

from fire_agent_demo.runtime.assurance.a_cham import AChamEngine
from fire_agent_demo.runtime.assurance.invalidation.contracts import stable_change_event_id

from .conftest import (
    compile_method_case,
    hard_block_event,
    runtime_context,
    unrelated_event,
)


def test_a_cham_transition_no_op_is_deterministic(assurance_db):
    runtime, bundle = compile_method_case(assurance_db)
    args = (
        bundle.initial_bundle.plan_version,
        bundle.actah_graph,
        tuple(bundle.certificates),
        unrelated_event(bundle),
        runtime_context(runtime, bundle),
    )
    first = AChamEngine().transition(*args)
    second = AChamEngine().transition(*args)
    assert first.status == "COMPLETED"
    assert first.selected_mode == "NO_OP"
    assert first.release_eligible
    assert first.result_hash == second.result_hash
    assert first.plan_version_after is first.plan_version_before
    assert len(first.invariant_checks) == 7


def test_a_cham_transition_hard_block_has_no_current_plan(assurance_db):
    runtime, bundle = compile_method_case(assurance_db)
    result = AChamEngine().transition(
        bundle.initial_bundle.plan_version,
        bundle.actah_graph,
        tuple(bundle.certificates),
        hard_block_event(bundle),
        runtime_context(runtime, bundle),
    )
    assert result.status == "SAFE_BLOCKED"
    assert result.selected_mode == "IMMEDIATE_SAFE_BLOCK"
    assert not result.release_eligible
    assert result.plan_version_after is None
    assert result.revoked_certificate_ids
    assert all(item["satisfied"] for item in result.invariant_checks)


def test_missing_repair_authority_fails_closed_without_certificate(assurance_db):
    runtime, bundle = compile_method_case(assurance_db)
    event = unrelated_event(bundle)
    payload = event.to_dict()
    payload["payload"] = {}
    payload["event_id"] = stable_change_event_id(payload)
    event = event.__class__.from_dict(payload)
    result = AChamEngine().transition(
        bundle.initial_bundle.plan_version,
        bundle.actah_graph,
        tuple(bundle.certificates),
        event,
        runtime_context(runtime, bundle),
    )
    assert result.status == "FAILED_CLOSED"
    assert not result.release_eligible
    assert not result.new_certificate_ids
    assert result.current_plan_pointer_updated is False
