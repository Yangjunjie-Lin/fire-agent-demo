from __future__ import annotations

from dataclasses import asdict

from fire_agent_demo.runtime.assurance.reverification import (
    IncrementalFullEquivalenceChecker,
    SelectiveReverificationService,
)
from fire_agent_demo.runtime.assurance.contracts.common import stable_hash
from tests.assurance.reverification_fixtures import (
    compile_base,
    make_bundle,
    recorded_authority,
)


def test_incremental_and_full_verdicts_are_equal_on_compatible_change(assurance_db):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    new = make_bundle(base, target=True)
    outcome = SelectiveReverificationService(
        clock=lambda: "2026-01-02T03:04:06+00:00"
    ).run(
        old_bundle=old,
        new_bundle=new,
        authority=recorded_authority(),
        persist=False,
    )
    assert outcome.equivalence.equivalent
    assert not outcome.equivalence.unsafe_incremental_acceptance


def test_deliberately_omitted_dependency_causes_differential_failure(assurance_db):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    new = make_bundle(base, target=True)
    outcome = SelectiveReverificationService(
        clock=lambda: "2026-01-02T03:04:06+00:00"
    ).run(old_bundle=old, new_bundle=new, authority=recorded_authority(), persist=False)
    payload = asdict(outcome.result)
    payload["dependency_verdicts"] = {}
    payload["result_hash"] = ""
    semantic = {key: value for key, value in payload.items() if key != "latency_ms"}
    payload["result_hash"] = stable_hash(
        {key: value for key, value in semantic.items() if key != "result_hash"}
    )
    omitted = outcome.result.__class__(**payload)
    comparison = IncrementalFullEquivalenceChecker().compare(
        incremental_result=omitted,
        full_result=outcome.full_result,
    )
    assert not comparison.equivalent
    assert comparison.dependency_mismatches


def test_incremental_overacceptance_is_fail_closed_by_equivalence_checker(assurance_db):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    new = make_bundle(base, target=True)
    outcome = SelectiveReverificationService(
        clock=lambda: "2026-01-02T03:04:06+00:00"
    ).run(old_bundle=old, new_bundle=new, authority=recorded_authority(), persist=False)
    dependency_id = next(iter(outcome.full_result.dependency_verdicts))
    full_payload = asdict(outcome.full_result)
    full_payload["dependency_verdicts"] = {
        **outcome.full_result.dependency_verdicts,
        dependency_id: "INVALID",
    }
    full_payload["result_hash"] = ""
    full_semantic = {
        key: value for key, value in full_payload.items() if key != "latency_ms"
    }
    full_payload["result_hash"] = stable_hash(
        {key: value for key, value in full_semantic.items() if key != "result_hash"}
    )
    full = outcome.full_result.__class__(**full_payload)
    comparison = IncrementalFullEquivalenceChecker().compare(
        incremental_result=outcome.result,
        full_result=full,
    )
    assert not comparison.equivalent
    assert comparison.unsafe_incremental_acceptance
    assert "DEPENDENCY_VERDICT_MISMATCH" in comparison.reason_codes
