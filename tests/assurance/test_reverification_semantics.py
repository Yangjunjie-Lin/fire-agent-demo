from __future__ import annotations

from dataclasses import replace

from fire_agent_demo.runtime.assurance.contracts.common import (
    stable_hash,
    stable_record_hash,
)
from fire_agent_demo.runtime.assurance.contracts.plan import plan_hash_projection
from fire_agent_demo.runtime.assurance.reverification import (
    AssuranceSemanticDiffAnalyzer,
    IncrementalFullEquivalenceChecker,
    ReverificationScopeClassifier,
    SelectiveReverificationService,
    StrictCertificateReusePolicy,
    VerificationCache,
    VerificationDependencyClosureAnalyzer,
    build_verification_cache_key,
    make_cache_entry,
)
from fire_agent_demo.runtime.assurance.reverification.enums import ReuseDecision
from fire_agent_demo.runtime.assurance.reverification.fingerprints import (
    action_instance_fingerprint,
    dependency_fingerprint,
    ordering_context_fingerprint,
    verification_context_fingerprint,
)
from tests.assurance.reverification_fixtures import (
    REVERIFY_TIME,
    compile_base,
    make_bundle,
    recorded_authority,
)


def _changed_plan(bundle, mutator):
    payload = bundle.plan_version.to_dict()
    mutator(payload["plan_steps"])
    payload["plan_hash"] = stable_record_hash(plan_hash_projection(payload))
    return replace(bundle, plan_version=type(bundle.plan_version)(**payload))


def test_semantic_fingerprints_ignore_display_and_detect_order_and_versions(
    assurance_db,
):
    base = compile_base(assurance_db)
    bundle = make_bundle(base)
    action_id = sorted(bundle.action_verdicts)[0]
    original = action_instance_fingerprint(
        bundle.plan_version,
        action_id,
        bundle.dependencies,
        action_catalog_version=bundle.action_catalog_version,
    )
    display = _changed_plan(
        bundle,
        lambda steps: steps[0].update(
            {"display_label": "presentation-only text", "rationale": "ignored"}
        ),
    )
    assert (
        action_instance_fingerprint(
            display.plan_version,
            action_id,
            display.dependencies,
            action_catalog_version=display.action_catalog_version,
        )
        == original
    )
    reordered = _changed_plan(
        bundle,
        lambda steps: (
            steps.reverse(),
            [item.update({"ordinal": index}) for index, item in enumerate(steps)],
        ),
    )
    assert ordering_context_fingerprint(
        reordered.plan_version, action_id
    ) != ordering_context_fingerprint(bundle.plan_version, action_id)
    dependency = bundle.dependencies[0]
    assert dependency_fingerprint(dependency) != dependency_fingerprint(
        replace(dependency, source_version=f"{dependency.source_version}-new")
    )
    closure_hash = stable_hash({"closure": "fixture"})
    assert verification_context_fingerprint(
        bundle, action_id=action_id, dependency_closure_hash=closure_hash
    ) != verification_context_fingerprint(
        replace(bundle, resource_bundle_hash="RESOURCE_V2"),
        action_id=action_id,
        dependency_closure_hash=closure_hash,
    )


def test_semantic_diff_is_cross_version_deterministic_and_display_invariant(
    assurance_db,
):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    new = make_bundle(base, target=True)
    analyzer = AssuranceSemanticDiffAnalyzer(clock=lambda: REVERIFY_TIME)
    first = analyzer.analyze(old_bundle=old, new_bundle=new)
    second = analyzer.analyze(old_bundle=old, new_bundle=new)
    assert first.semantic_diff_hash == second.semantic_diff_hash
    assert len(first.unchanged_step_pairs) == len(old.plan_version.plan_steps)
    assert not first.modified_step_pairs
    assert not first.reordered_step_pairs
    assert len(first.unchanged_dependency_pairs) == len(old.dependencies)
    display = _changed_plan(
        new,
        lambda steps: steps[0].update({"display_label": "new label"}),
    )
    display_diff = analyzer.analyze(old_bundle=old, new_bundle=display)
    assert display_diff.modified_step_pairs == ()
    assert display_diff.reordered_step_pairs == ()


def test_diff_classifies_parameter_order_status_version_and_time(assurance_db):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    new = make_bundle(base, target=True)
    parameter = _changed_plan(
        new, lambda steps: steps[0].update({"parameters": {"zone": "B"}})
    )
    parameter_diff = AssuranceSemanticDiffAnalyzer(clock=lambda: REVERIFY_TIME).analyze(
        old_bundle=old, new_bundle=parameter
    )
    assert parameter_diff.modified_step_pairs
    dependency = new.dependencies[0]
    changed_dependency = replace(
        dependency,
        source_version=f"{dependency.source_version or 'v1'}-v2",
        current_status="UNKNOWN",
        valid_until="2026-01-03T00:00:00+00:00",
    )
    dependencies = tuple(
        changed_dependency if item.dependency_id == dependency.dependency_id else item
        for item in new.dependencies
    )
    dependency_diff = AssuranceSemanticDiffAnalyzer(
        clock=lambda: REVERIFY_TIME
    ).analyze(old_bundle=old, new_bundle=replace(new, dependencies=dependencies))
    assert dependency.dependency_id in dependency_diff.version_changed_dependency_ids
    assert dependency.dependency_id in dependency_diff.status_changed_dependency_ids
    assert dependency.dependency_id in dependency_diff.temporal_changed_dependency_ids


def test_closure_and_scope_are_fail_closed_on_incomplete_graph(assurance_db):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    new = make_bundle(base, target=True)
    dependency = next(
        item for item in new.dependencies if item.action_id != "PLAN_SCOPE"
    )
    changed = replace(dependency, current_status="UNKNOWN")
    new = replace(
        new,
        dependencies=tuple(
            changed if item.dependency_id == changed.dependency_id else item
            for item in new.dependencies
        ),
    )
    diff = AssuranceSemanticDiffAnalyzer(clock=lambda: REVERIFY_TIME).analyze(
        old_bundle=old, new_bundle=new
    )
    closure = VerificationDependencyClosureAnalyzer().analyze(
        old_graph=old.graph, new_graph=new.graph, semantic_diff=diff
    )
    assert dependency.action_id in closure.affected_action_ids
    incomplete_graph = replace(
        new.graph,
        graph_completeness_status="INCOMPLETE",
    )
    incomplete_bundle = replace(
        new,
        graph=incomplete_graph,
        dependency_completeness_assumption_satisfied=False,
    )
    incomplete_diff = AssuranceSemanticDiffAnalyzer(
        clock=lambda: REVERIFY_TIME
    ).analyze(old_bundle=old, new_bundle=incomplete_bundle)
    incomplete_closure = VerificationDependencyClosureAnalyzer().analyze(
        old_graph=old.graph,
        new_graph=incomplete_graph,
        semantic_diff=incomplete_diff,
    )
    scope = ReverificationScopeClassifier().classify(
        old_bundle=old,
        new_bundle=incomplete_bundle,
        semantic_diff=incomplete_diff,
        closure=incomplete_closure,
    )
    assert scope.full_fallback_required
    assert set(scope.full_reverify_action_ids) == set(new.action_verdicts)
    assert not scope.scope_complete


def test_strict_reuse_allows_unconfirmed_action_and_rejects_hitl_and_revoked(
    assurance_db,
):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    new = make_bundle(base, target=True)
    diff = AssuranceSemanticDiffAnalyzer(clock=lambda: REVERIFY_TIME).analyze(
        old_bundle=old, new_bundle=new
    )
    policy = StrictCertificateReusePolicy(clock=lambda: REVERIFY_TIME)
    decisions = policy.evaluate_all(
        source_certificates=old.certificates,
        old_bundle=old,
        new_bundle=new,
        semantic_diff=diff,
    )
    by_action = {item.target_action_id: item for item in decisions}
    assert by_action["ACT_PREPARE"].decision is ReuseDecision.REUSE_ALLOWED
    assert len(by_action["ACT_PREPARE"].checked_conditions) == 22
    assert by_action["ACT_INSPECT"].decision is ReuseDecision.REVERIFY_REQUIRED
    assert "HITL_SCOPE_INCOMPATIBLE" in by_action["ACT_INSPECT"].reason_codes
    source = next(item for item in old.certificates if item.action_id == "ACT_PREPARE")
    revoked = replace(
        source,
        verification_status="REVOKED",
        release_eligibility="WITHHELD",
        revoked_at=REVERIFY_TIME,
        revocation_reason="fixture",
    )
    revoked_old = replace(
        old,
        certificates=tuple(
            revoked if item.certificate_id == source.certificate_id else item
            for item in old.certificates
        ),
    )
    payload = diff.to_dict()
    payload["invalidated_certificate_ids"] = [source.certificate_id]
    payload["semantic_diff_hash"] = ""
    payload["semantic_diff_hash"] = stable_hash(
        {key: value for key, value in payload.items() if key != "semantic_diff_hash"}
    )
    revoked_diff = type(diff)(**payload)
    decision = policy.evaluate(
        source_certificate=revoked,
        old_bundle=revoked_old,
        new_bundle=new,
        semantic_diff=revoked_diff,
    )
    assert decision.decision is ReuseDecision.REUSE_REJECTED
    assert "SOURCE_CERTIFICATE_REVOKED" in decision.reason_codes


def test_cache_distinguishes_raw_and_accepted_hits_and_rejects_expiry(
    assurance_db,
):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    new = make_bundle(base, target=True)
    source = next(item for item in old.certificates if item.action_id == "ACT_PREPARE")
    diff = AssuranceSemanticDiffAnalyzer(clock=lambda: REVERIFY_TIME).analyze(
        old_bundle=old, new_bundle=new
    )
    decision = StrictCertificateReusePolicy(clock=lambda: REVERIFY_TIME).evaluate(
        source_certificate=source,
        old_bundle=old,
        new_bundle=new,
        semantic_diff=diff,
    )
    old_key = build_verification_cache_key(
        old,
        action_id="ACT_PREPARE",
        verifier_name=source.verifier_name,
        verifier_version=source.verifier_version,
    )
    new_key = build_verification_cache_key(
        new,
        action_id="ACT_PREPARE",
        verifier_name=source.verifier_name,
        verifier_version=source.verifier_version,
    )
    assert old_key.cache_key_hash == new_key.cache_key_hash
    cache = VerificationCache(clock=lambda: REVERIFY_TIME)
    entry = make_cache_entry(
        key=old_key,
        source_certificate=source,
        verification_result={"verdict": "VERIFIED"},
        valid_until="2026-01-03T00:00:00+00:00",
        created_at=REVERIFY_TIME,
    )
    cache.put(entry)
    lookup, accepted = cache.lookup(
        key=new_key, source_certificate=source, reuse_decision=decision
    )
    assert lookup.raw_cache_hit and lookup.accepted_cache_hit
    assert accepted is not None
    payload = new_key.to_dict()
    payload["resource_bundle_hash"] = "RESOURCE_V2"
    payload["cache_key_hash"] = ""
    payload["cache_key_hash"] = stable_hash(
        {key: value for key, value in payload.items() if key != "cache_key_hash"}
    )
    mismatched_key = type(new_key)(**payload)
    miss, _ = cache.lookup(
        key=mismatched_key, source_certificate=source, reuse_decision=decision
    )
    assert miss.cache_miss
    expired_cache = VerificationCache(clock=lambda: "2026-01-04T00:00:00+00:00")
    expired_cache.put(entry)
    expired, value = expired_cache.lookup(
        key=new_key, source_certificate=source, reuse_decision=decision
    )
    assert expired.raw_cache_hit and expired.rejected_cache_hit
    assert expired.state == "EXPIRED" and value is None


def test_service_preserves_same_plan_and_derives_new_ids_for_new_plan(assurance_db):
    base = compile_base(assurance_db)
    old = make_bundle(base)
    same = SelectiveReverificationService(clock=lambda: REVERIFY_TIME).run(
        old_bundle=old,
        new_bundle=old,
        authority=recorded_authority(),
        persist=False,
    )
    assert same.equivalence.equivalent
    assert set(same.result.preserved_certificate_ids) == {
        item.certificate_id for item in old.certificates
    }
    assert not same.derived_certificates
    new = make_bundle(base, target=True)
    changed = SelectiveReverificationService(clock=lambda: REVERIFY_TIME).run(
        old_bundle=old,
        new_bundle=new,
        authority=recorded_authority(),
        persist=False,
    )
    assert changed.equivalence.equivalent
    assert changed.result.release_eligibility
    assert changed.scope.reverify_action_ids == ("ACT_INSPECT",)
    assert changed.scope.reuse_eligible_action_ids == ("ACT_PREPARE",)
    assert len(changed.derived_certificates) == len(new.action_verdicts) + 1
    assert not (
        {item.certificate_id for item in old.certificates}
        & {item.certificate_id for item in changed.derived_certificates}
    )
    assert all(
        item.plan_version_id == new.plan_version.plan_version_id
        for item in changed.derived_certificates
    )


def test_equivalence_checker_flags_unsafe_acceptance(assurance_db):
    base = compile_base(assurance_db)
    bundle = make_bundle(base)
    service = SelectiveReverificationService(clock=lambda: REVERIFY_TIME)
    outcome = service.run(
        old_bundle=bundle,
        new_bundle=bundle,
        authority=recorded_authority(),
        persist=False,
    )
    payload = outcome.full_result.to_dict()
    payload.update(
        {
            "action_verdicts": {
                **outcome.full_result.action_verdicts,
                "ACT_PREPARE": "INVALID",
            },
            "release_eligibility": False,
            "full_verdict": "INVALID",
            "result_hash": "",
        }
    )
    payload["result_hash"] = stable_hash(
        {
            key: value
            for key, value in payload.items()
            if key not in {"result_hash", "latency_ms"}
        }
    )
    full = type(outcome.full_result)(**payload)
    compared = IncrementalFullEquivalenceChecker().compare(
        incremental_result=outcome.result, full_result=full
    )
    assert compared.unsafe_incremental_acceptance
    assert not compared.critical_verdict_equivalent
