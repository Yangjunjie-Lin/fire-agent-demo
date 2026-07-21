from __future__ import annotations

from dataclasses import replace

from fire_agent_demo.runtime.assurance.reverification.baselines import (
    action_id_only_reuse,
    changed_step_only,
    full_reverification,
    hash_only_reuse,
    no_cache_selective,
)
from fire_agent_demo.runtime.assurance.reverification.exhaustive import (
    evaluate_small_instance,
    iter_small_instances,
    run_exhaustive_small_instances,
)
from tests.assurance.reverification_fixtures import (
    compile_base,
    make_bundle,
    recorded_authority,
)


def test_fixed_baselines_are_isolated_from_canonical_authority(assurance_db):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    new = make_bundle(base, target=True)
    authority = recorded_authority()
    full = authority.verify_full(new)

    full_baseline = full_reverification(bundle=new, authority=authority)
    no_cache = no_cache_selective(old_bundle=old, new_bundle=new, authority=authority)
    action_only = action_id_only_reuse(old_bundle=old, new_bundle=new, full_result=full)
    hash_only = hash_only_reuse(old_bundle=old, new_bundle=new, full_result=full)
    step_only = changed_step_only(old_bundle=old, new_bundle=new, full_result=full)

    assert full_baseline.scope_ratio == 1.0 and not full_baseline.uses_cache
    assert no_cache.uses_canonical_reuse_policy and not no_cache.uses_cache
    assert not action_only.uses_canonical_reuse_policy
    assert not hash_only.uses_closure
    assert not step_only.uses_closure


def test_unsafe_action_id_baseline_is_exposed_as_diagnostic(assurance_db):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    new = make_bundle(base, target=True)
    full = recorded_authority().verify_full(new)
    unsafe_full = replace(
        full,
        action_verdicts={**full.action_verdicts, "ACT_PREPARE": "INVALID"},
        release_eligibility=False,
    )
    result = action_id_only_reuse(
        old_bundle=old, new_bundle=new, full_result=unsafe_full
    )
    assert result.unsafe_acceptance
    assert not result.critical_agreement
    step_result = changed_step_only(
        old_bundle=old, new_bundle=new, full_result=unsafe_full
    )
    assert step_result.unsafe_acceptance
    assert not step_result.critical_agreement


def test_small_instance_domain_is_complete_and_fail_closed():
    cases = list(iter_small_instances())
    assert len(cases) == 61_440
    summary = run_exhaustive_small_instances()
    assert summary.cases == len(cases)
    assert summary.critical_agreement == 1.0
    assert summary.unsafe_incremental_acceptances == 0
    assert summary.critical_mismatches == 0
    assert summary.fallback_cases > 0
    assert summary.proof_reuse_cases > 0


def test_exhaustive_model_rejects_unsafe_source_states():
    sample = next(iter(iter_small_instances()))
    for certificate_state in ("REVOKED", "INCOMPLETE"):
        result = evaluate_small_instance(
            replace(sample, certificate_state=certificate_state)
        )
        assert not result.incremental_accepts
        assert not result.proof_reuse_allowed
    for dependency_status in ("INVALID", "UNKNOWN", "CONFLICTED"):
        result = evaluate_small_instance(
            replace(sample, dependency_status=dependency_status)
        )
        assert not result.incremental_accepts
        assert not result.proof_reuse_allowed
