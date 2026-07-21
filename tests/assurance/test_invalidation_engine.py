from __future__ import annotations

from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.contracts import (
    CERTIFICATE_DEPENDENCY_SCHEMA_VERSION,
    CertificateDependency,
    stable_hash,
    stable_record_hash,
)
from fire_agent_demo.runtime.assurance.contracts.plan import plan_hash_projection
from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.dependency.contracts import (
    COMPLETENESS_SCHEMA_VERSION,
    DependencyCompletenessReport,
)
from fire_agent_demo.runtime.assurance.graph import ACTAHBuilder
from fire_agent_demo.runtime.assurance.invalidation import (
    InvalidationPropagationEngine,
    build_change_event,
    compare_incremental_to_full,
    run_full_assurance_reverification,
)

from scripts.a_cham.compile_initial_assurance import _fixture
from tests.assurance.prompt3_fixtures import make_runtime_result, make_state_input


T0 = "2026-01-02T03:04:05+00:00"
T1 = "2026-01-02T03:04:06+00:00"


def _bundle(connection, *, rich: bool = False, persist: bool = False):
    if rich:
        runtime, state = make_runtime_result(), make_state_input()
    else:
        runtime, state = _fixture()
    return DependencyCompilationService(
        connection, clock=lambda: T0
    ).compile_and_persist(runtime, state_input=state, dry_run=not persist)


def _dependency(bundle, dependency_type: str, source_contains: str | None = None):
    return next(
        item
        for item in bundle.compilation.compiled_dependencies
        if item.dependency_type == dependency_type
        and (source_contains is None or source_contains in item.dependency_source_id)
    )


def _event(
    bundle,
    event_type: str,
    dependency,
    *,
    new_status=None,
    subject_type=None,
    authority=None,
):
    subject_type = (
        subject_type
        or {
            "STATE": "DYNAMIC_STATE",
            "EVIDENCE": "EVIDENCE",
            "RULE": "RULE",
            "CONFIRMATION": "HUMAN_CONFIRMATION",
            "RESOURCE": "RESOURCE_VERSION",
            "AUTHORITY": "RESOURCE_VERSION",
            "RELEASE_OBLIGATION": "RELEASE_OBLIGATION",
        }[dependency.dependency_type]
    )
    authority = (
        authority
        or {
            "DYNAMIC_STATE": "STATE_SOURCE",
            "EVIDENCE": "EVIDENCE_SOURCE",
            "RULE": "RULE_AUTHORITY",
            "HUMAN_CONFIRMATION": "HITL_AUTHORITY",
            "RESOURCE_VERSION": "RESOURCE_SYSTEM",
            "RELEASE_OBLIGATION": "SAFETY_AUTHORITY",
        }[subject_type]
    )
    return build_change_event(
        event_type=event_type,
        scene_id=bundle.initial_bundle.plan_version.scene_id,
        incident_id=bundle.initial_bundle.plan_version.incident_id,
        plan_id=bundle.initial_bundle.plan_version.plan_id,
        plan_version_id=bundle.initial_bundle.plan_version.plan_version_id,
        subject_type=subject_type,
        subject_id=dependency.dependency_source_id,
        subject_version_before=dependency.source_version or "legacy-v1",
        subject_version_after=(dependency.source_version or "legacy-v1") + "-next",
        previous_status=dependency.current_status,
        new_status=new_status,
        snapshot_id_before=dependency.snapshot_id,
        snapshot_id_after=dependency.snapshot_id,
        observed_at=T1,
        received_at=T1,
        effective_at=T1,
        source=authority.lower(),
        authority_level=authority,
        payload={},
        provenance={"fixture": True},
    )


def _propagate(
    bundle,
    event,
    *,
    graph=None,
    plan=None,
    dependencies=None,
    links=None,
    completeness=None,
):
    return InvalidationPropagationEngine().propagate(
        event=event,
        graph=graph or bundle.actah_graph,
        plan_version=plan or bundle.initial_bundle.plan_version,
        dependencies=dependencies or bundle.compilation.compiled_dependencies,
        certificates=bundle.certificates,
        certificate_dependencies=links or bundle.certificate_dependencies,
        completeness_report=completeness or bundle.compilation.completeness_report,
        at_time=T1,
    )


@pytest.mark.parametrize(
    (
        "event_type",
        "dependency_type",
        "source",
        "expected_status",
        "expected_disposition",
    ),
    [
        ("STATE_CHANGED", "STATE", None, "INVALID", "REVOKE"),
        ("STATE_EXPIRED", "STATE", None, "UNKNOWN", "RECHECK_REQUIRED"),
        ("SENSOR_CONFLICT", "STATE", None, "CONFLICTED", "RECHECK_REQUIRED"),
        ("EVIDENCE_CONTRADICTED", "EVIDENCE", None, "CONFLICTED", "RECHECK_REQUIRED"),
        ("RULE_SUPERSEDED", "RULE", None, "INVALID", "REVOKE"),
        (
            "RESOURCE_VERSION_CHANGED",
            "RESOURCE",
            "RESOURCE_BUNDLE",
            "UNKNOWN",
            "RECHECK_REQUIRED",
        ),
        (
            "HARD_BLOCK_ACTIVATED",
            "RELEASE_OBLIGATION",
            "NO_BLOCKED_ACTION",
            "INVALID",
            "REVOKE",
        ),
    ],
)
def test_fixed_event_propagation_is_fail_closed(
    assurance_db,
    event_type,
    dependency_type,
    source,
    expected_status,
    expected_disposition,
):
    bundle = _bundle(assurance_db)
    dependency = _dependency(bundle, dependency_type, source)
    event = _event(
        bundle,
        event_type,
        dependency,
        new_status="INVALID" if event_type == "STATE_CHANGED" else None,
    )
    result = _propagate(bundle, event)
    assert result.admission_result.admitted
    assert result.direct_invalidation_result.matched_dependency_ids == (
        dependency.dependency_id,
    )
    assert (
        result.direct_invalidation_result.new_status_by_object[dependency.dependency_id]
        == expected_status
    )
    assert expected_disposition in set(result.certificate_dispositions.values())
    assert result.plan_release_eligibility_after is False
    assert not (
        set(result.preservable_certificate_ids)
        & set(result.recheck_required_certificate_ids)
    )


def test_confirmation_expiry_revokes_release(assurance_db):
    bundle = _bundle(assurance_db, rich=True)
    dependency = _dependency(bundle, "CONFIRMATION")
    event = _event(bundle, "CONFIRMATION_EXPIRED", dependency)
    result = _propagate(bundle, event)
    assert dependency.dependency_id in result.invalidated_dependency_ids
    assert result.plan_release_eligibility_after is False
    assert result.revoked_certificate_ids


def test_unrelated_and_still_valid_state_event_do_not_expand_scope(assurance_db):
    bundle = _bundle(assurance_db)
    dependency = _dependency(bundle, "STATE")
    still_valid = _event(bundle, "STATE_CHANGED", dependency, new_status="VALID")
    result = _propagate(bundle, still_valid)
    assert not result.affected_action_ids
    assert set(result.preservable_certificate_ids) == {
        item.certificate_id for item in bundle.certificates
    }
    unrelated = build_change_event(
        event_type="STATE_CHANGED",
        scene_id=bundle.initial_bundle.plan_version.scene_id,
        incident_id=bundle.initial_bundle.plan_version.incident_id,
        plan_id=bundle.initial_bundle.plan_version.plan_id,
        plan_version_id=bundle.initial_bundle.plan_version.plan_version_id,
        subject_type="DYNAMIC_STATE",
        subject_id="UNRELATED_STATE",
        subject_version_before="v1",
        subject_version_after="v2",
        previous_status="VALID",
        new_status="INVALID",
        observed_at=T1,
        received_at=T1,
        effective_at=T1,
        source="state_source",
        authority_level="STATE_SOURCE",
    )
    rejected = _propagate(bundle, unrelated)
    assert not rejected.admission_result.admitted
    assert not rejected.affected_action_ids


def _or_bundle(bundle, *, alternative_status="VALID"):
    original = _dependency(bundle, "EVIDENCE")
    group_id = "GROUP_EVIDENCE_ALTERNATIVES"
    first = replace(original, logical_group_id=group_id, logical_operator="OR")
    alternative = replace(
        original,
        dependency_id="DEP_EVIDENCE_ALTERNATIVE",
        dependency_source_id="EVID_ALTERNATIVE",
        source_version="evidence-alt-v1",
        logical_group_id=group_id,
        logical_operator="OR",
        current_status=alternative_status,
        provenance={
            **original.provenance,
            "source_record_hash": stable_hash({"alt": True}),
        },
    )
    dependencies = tuple(
        alternative
        if item.dependency_id == "NEVER"
        else first
        if item.dependency_id == original.dependency_id
        else item
        for item in bundle.compilation.compiled_dependencies
    ) + (alternative,)
    links = list(bundle.certificate_dependencies)
    for certificate in bundle.certificates:
        links.append(
            CertificateDependency(
                certificate_dependency_id=f"CLINK_ALT_{certificate.certificate_id}",
                certificate_id=certificate.certificate_id,
                dependency_id=alternative.dependency_id,
                dependency_hash=alternative.dependency_hash(),
                dependency_status_at_issue=alternative_status,
                source_version_at_issue=alternative.source_version,
                snapshot_id_at_issue=alternative.snapshot_id,
                is_critical=True,
                schema_version=CERTIFICATE_DEPENDENCY_SCHEMA_VERSION,
                created_at=T0,
                updated_at=T0,
                source="test",
                provenance={"fixture": True},
                metadata={},
            )
        )
    graph = ACTAHBuilder(clock=lambda: T0).build(
        plan_version=bundle.initial_bundle.plan_version,
        plan_dependencies=dependencies,
        certificates=bundle.certificates,
        certificate_dependencies=links,
        state_snapshot=bundle.initial_bundle.state_snapshot,
        dependency_compilation_status="COMPLETE",
        catalog_action_ids=tuple(
            step["action_id"] for step in bundle.initial_bundle.plan_version.plan_steps
        ),
    )
    return original, dependencies, tuple(links), graph


def test_or_one_failed_alternative_preserves_action_and_certificate(assurance_db):
    bundle = _bundle(assurance_db)
    original, dependencies, links, graph = _or_bundle(bundle)
    event = _event(bundle, "EVIDENCE_CONTRADICTED", original, new_status="INVALID")
    result = _propagate(
        bundle, event, graph=graph, dependencies=dependencies, links=links
    )
    assert not result.affected_action_ids
    assert not result.revoked_certificate_ids
    assert set(result.preservable_certificate_ids) == {
        item.certificate_id for item in bundle.certificates
    }


def test_or_all_failed_invalidates_action(assurance_db):
    bundle = _bundle(assurance_db)
    original, dependencies, links, graph = _or_bundle(
        bundle, alternative_status="INVALID"
    )
    event = _event(bundle, "EVIDENCE_CONTRADICTED", original, new_status="INVALID")
    result = _propagate(
        bundle, event, graph=graph, dependencies=dependencies, links=links
    )
    assert result.invalidated_action_ids
    assert result.revoked_certificate_ids


def test_downstream_step_affected_parallel_step_preserved(assurance_db):
    bundle = _bundle(assurance_db, rich=True)
    plan = bundle.initial_bundle.plan_version
    steps = [dict(item) for item in plan.plan_steps]
    steps[0]["status"] = "COMPLETED"
    steps[1]["status"] = "RUNNING"
    steps.append(
        {
            "step_id": "STEP_PARALLEL",
            "ordinal": len(steps),
            "step_index": len(steps),
            "action_id": "ACT_PARALLEL",
            "status": "PLANNED",
            "predecessor_step_ids": [],
            "dependency_step_ids": [],
            "source_candidate_id": "ACT_PARALLEL",
            "rationale_reference": None,
        }
    )
    payload = plan.to_dict()
    payload["plan_steps"] = steps
    payload["plan_hash"] = ""
    payload["plan_hash"] = stable_record_hash(plan_hash_projection(payload))
    parallel_plan = plan.__class__(**payload)
    graph = ACTAHBuilder(clock=lambda: T0).build(
        plan_version=parallel_plan,
        plan_dependencies=bundle.compilation.compiled_dependencies,
        certificates=bundle.certificates,
        certificate_dependencies=bundle.certificate_dependencies,
        state_snapshot=bundle.initial_bundle.state_snapshot,
        dependency_compilation_status="COMPLETE",
        catalog_action_ids=("ACT_PREPARE", "ACT_INSPECT", "ACT_PARALLEL"),
    )
    rule = _dependency(bundle, "RULE", "RULE_PREPARE")
    event = _event(bundle, "RULE_SUPERSEDED", rule)
    result = _propagate(bundle, event, graph=graph, plan=parallel_plan)
    assert result.affected_plan_step_ids
    assert result.affected_downstream_step_ids
    assert "STEP_PARALLEL" in result.unaffected_plan_step_ids
    assert steps[0]["step_id"] in result.completed_plan_step_ids
    assert steps[1]["step_id"] in result.currently_executing_plan_step_ids
    assert "STEP_PARALLEL" in result.future_plan_step_ids


def test_incomplete_dependency_assumption_revokes_release_and_requires_recheck(
    assurance_db,
):
    bundle = _bundle(assurance_db)
    report = bundle.compilation.completeness_report
    payload = report.to_dict()
    payload.update(
        dependency_completeness_assumption_satisfied=False,
        status="INCOMPLETE",
        reason_codes=sorted(set((*payload["reason_codes"], "TEST_INCOMPLETE"))),
        report_hash="",
        schema_version=COMPLETENESS_SCHEMA_VERSION,
    )
    payload["report_hash"] = stable_hash(
        {key: value for key, value in payload.items() if key != "report_hash"}
    )
    incomplete = DependencyCompletenessReport(**payload)
    dependency = _dependency(bundle, "RULE")
    event = _event(bundle, "RULE_SUPERSEDED", dependency)
    result = _propagate(bundle, event, completeness=incomplete)
    assert result.theorem_preconditions_satisfied is False
    assert result.plan_release_eligibility_after is False
    assert "DEPENDENCY_COMPLETENESS_UNSATISFIED" in result.reason_codes


def test_propagation_is_deterministic_cycle_safe_and_matches_full_oracle(assurance_db):
    bundle = _bundle(assurance_db)
    dependency = _dependency(bundle, "RULE")
    event = _event(bundle, "RULE_SUPERSEDED", dependency)
    first = _propagate(bundle, event)
    second = _propagate(bundle, event)
    assert first.propagation_hash == second.propagation_hash
    assert first.propagation_trace == second.propagation_trace
    full = run_full_assurance_reverification(
        event=event,
        graph=bundle.actah_graph,
        plan_version=bundle.initial_bundle.plan_version,
        dependencies=bundle.compilation.compiled_dependencies,
        certificates=bundle.certificates,
        certificate_dependencies=bundle.certificate_dependencies,
        completeness_report=bundle.compilation.completeness_report,
        at_time=T1,
    )
    differential = compare_incremental_to_full(first, full)
    assert differential.incremental_full_agreement
    assert differential.unsafe_preservation_ids == ()
    assert differential.critical_verdict_mismatch_count == 0
