from __future__ import annotations

from fire_agent_demo.runtime.assurance.a_cham import AChamRuntimeContext
from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.invalidation import build_change_event
from scripts.a_cham.compile_initial_assurance import _fixture


T0 = "2026-01-02T03:04:05+00:00"
T1 = "2026-01-02T03:04:06+00:00"


def compile_method_case(connection):
    runtime, state = _fixture()
    bundle = DependencyCompilationService(
        connection, clock=lambda: T0
    ).compile_and_persist(runtime, state_input=state, dry_run=True)
    return runtime, bundle


def runtime_context(runtime, bundle, **changes):
    values = {
        "at_time": T1,
        "dependencies": tuple(bundle.compilation.compiled_dependencies),
        "certificate_dependencies": tuple(bundle.certificate_dependencies),
        "completeness_report": bundle.compilation.completeness_report,
        "state_snapshot": bundle.initial_bundle.state_snapshot,
        "dependency_compilation_hash": bundle.compilation.compilation_hash,
        "action_catalog": tuple(runtime["agent_output"]["action_catalog"]),
    }
    values.update(changes)
    return AChamRuntimeContext(**values)


def unrelated_event(bundle):
    plan = bundle.initial_bundle.plan_version
    return build_change_event(
        event_type="STATE_CHANGED",
        scene_id=plan.scene_id,
        incident_id=plan.incident_id,
        plan_id=plan.plan_id,
        plan_version_id=plan.plan_version_id,
        subject_type="DYNAMIC_STATE",
        subject_id="AUDITED_UNRELATED_STATE",
        subject_version_before="state-v1",
        subject_version_after="state-v2",
        previous_status="VALID",
        new_status="INVALID",
        observed_at=T1,
        received_at=T1,
        effective_at=T1,
        source="state_source",
        authority_level="STATE_SOURCE",
        payload={"audited_unrelated": True},
        provenance={"fixture": True},
    )


def hard_block_event(bundle):
    dependency = next(
        item
        for item in bundle.compilation.compiled_dependencies
        if item.dependency_type == "RELEASE_OBLIGATION"
        and "NO_BLOCKED_ACTION" in item.dependency_source_id
    )
    plan = bundle.initial_bundle.plan_version
    return build_change_event(
        event_type="HARD_BLOCK_ACTIVATED",
        scene_id=plan.scene_id,
        incident_id=plan.incident_id,
        plan_id=plan.plan_id,
        plan_version_id=plan.plan_version_id,
        subject_type="RELEASE_OBLIGATION",
        subject_id=dependency.dependency_source_id,
        subject_version_before=dependency.source_version or "release-v1",
        subject_version_after=(dependency.source_version or "release-v1") + "-next",
        previous_status=dependency.current_status,
        new_status="INVALID",
        snapshot_id_before=dependency.snapshot_id,
        snapshot_id_after=dependency.snapshot_id,
        observed_at=T1,
        received_at=T1,
        effective_at=T1,
        source="safety_authority",
        authority_level="SAFETY_AUTHORITY",
        provenance={"fixture": True},
    )
