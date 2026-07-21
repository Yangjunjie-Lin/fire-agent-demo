from __future__ import annotations

from dataclasses import replace
from fire_agent_demo.runtime.assurance.contracts import PlanVersion
from fire_agent_demo.runtime.assurance.contracts.common import (
    stable_hash,
    stable_record_hash,
)
from fire_agent_demo.runtime.assurance.contracts.plan import plan_hash_projection
from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.graph import ACTAHBuilder
from fire_agent_demo.runtime.assurance.reverification import ExistingAuthorityAdapter
from fire_agent_demo.runtime.assurance.reverification.contracts import (
    AssuranceBundle,
    AuthorityVerificationResult,
)
from fire_agent_demo.runtime.assurance.storage import (
    ACTAHGraphSnapshotRepository,
    PlanDependencyRepository,
    PlanVersionRepository,
)
from tests.assurance.prompt3_fixtures import (
    FIXED_TIME,
    make_runtime_result,
    make_state_input,
)


REVERIFY_TIME = "2026-01-02T03:04:07+00:00"


def compile_base(connection):
    return DependencyCompilationService(
        connection, clock=lambda: FIXED_TIME
    ).compile_and_persist(make_runtime_result(), state_input=make_state_input())


def clone_target(base, *, persist: bool = False, connection=None):
    old_plan = base.initial_bundle.plan_version
    plan_payload = old_plan.to_dict()
    plan_payload.update(
        {
            "plan_version_id": f"{old_plan.plan_version_id}_REVERIFY_V2",
            "version_number": old_plan.version_number + 1,
            "parent_plan_version_id": old_plan.plan_version_id,
            "trigger_event_ids": ["EVENT_REVERIFY_FIXTURE"],
            "release_status": "NOT_ELIGIBLE",
            "created_at": REVERIFY_TIME,
            "updated_at": REVERIFY_TIME,
            "provenance": {
                **old_plan.provenance,
                "repair_run_id": "REPAIR_REVERIFY_FIXTURE",
            },
            "plan_hash": "",
        }
    )
    plan_payload["plan_hash"] = stable_record_hash(plan_hash_projection(plan_payload))
    target_plan = PlanVersion(**plan_payload)
    dependencies = tuple(
        replace(
            item,
            dependency_id=f"{item.dependency_id}_V2",
            plan_version_id=target_plan.plan_version_id,
            updated_at=REVERIFY_TIME,
            created_at=REVERIFY_TIME,
        )
        for item in base.compilation.compiled_dependencies
    )
    dependency_map = {item.dependency_id: item for item in dependencies}
    target_certificates = []
    target_links = []
    from fire_agent_demo.runtime.assurance.contracts import (
        AssuranceCertificate,
        CertificateDependency,
    )

    for old_certificate in base.certificates:
        scoped = [
            dependency_map[f"{link.dependency_id}_V2"]
            for link in base.certificate_dependencies
            if link.certificate_id == old_certificate.certificate_id
            and f"{link.dependency_id}_V2" in dependency_map
        ]
        cert_payload = old_certificate.to_dict()
        cert_payload.update(
            {
                "certificate_id": f"{old_certificate.certificate_id}_V2BASE",
                "plan_version_id": target_plan.plan_version_id,
                "dependency_hash": stable_hash(
                    sorted(item.dependency_hash() for item in scoped)
                ),
                "created_at": REVERIFY_TIME,
                "updated_at": REVERIFY_TIME,
                "revoked_at": None,
                "revocation_reason": None,
                "verification_status": "VERIFIED",
                "proof_payload": {
                    **old_certificate.proof_payload,
                    "plan_version_id": target_plan.plan_version_id,
                },
                "provenance": {
                    **old_certificate.provenance,
                    "derived_from_certificate_id": old_certificate.certificate_id,
                },
                "certificate_hash": "",
            }
        )
        cert_payload["certificate_hash"] = stable_record_hash(
            cert_payload,
            exclude=(
                "certificate_hash",
                "verification_status",
                "release_eligibility",
                "created_at",
                "updated_at",
                "revoked_at",
                "revocation_reason",
            ),
        )
        target_certificate = AssuranceCertificate(**cert_payload)
        target_certificates.append(target_certificate)
        for dependency in scoped:
            target_links.append(
                CertificateDependency(
                    certificate_dependency_id=f"{target_certificate.certificate_id}_{dependency.dependency_id}",
                    certificate_id=target_certificate.certificate_id,
                    dependency_id=dependency.dependency_id,
                    dependency_hash=dependency.dependency_hash(),
                    dependency_status_at_issue=dependency.current_status,
                    source_version_at_issue=dependency.source_version,
                    snapshot_id_at_issue=dependency.snapshot_id,
                    is_critical=dependency.is_hard,
                    schema_version="a-cham-certificate-dependency-v1",
                    created_at=REVERIFY_TIME,
                    updated_at=REVERIFY_TIME,
                    source="fixture",
                    provenance={},
                    metadata={},
                )
            )
    graph = ACTAHBuilder(clock=lambda: REVERIFY_TIME).build(
        plan_version=target_plan,
        plan_dependencies=dependencies,
        certificates=target_certificates,
        certificate_dependencies=target_links,
        state_snapshot=base.initial_bundle.state_snapshot,
        dependency_compilation_status=base.compilation.status,
        missing_dependency_categories=base.compilation.completeness_report.missing_dependency_categories,
        catalog_action_ids=[
            item["action_id"]
            for item in base.initial_bundle.normalized_result.action_catalog
        ],
    )
    if persist:
        assert connection is not None
        PlanVersionRepository(connection).create(target_plan)
        for dependency in dependencies:
            PlanDependencyRepository(connection).create(dependency)
        from fire_agent_demo.runtime.assurance.storage import (
            AssuranceCertificateRepository,
            CertificateDependencyRepository,
        )

        for certificate in target_certificates:
            AssuranceCertificateRepository(connection).create(certificate)
        for link in target_links:
            CertificateDependencyRepository(connection).create(link)
        ACTAHGraphSnapshotRepository(connection).create(graph)
        connection.commit()
    return (
        target_plan,
        dependencies,
        graph,
        tuple(target_certificates),
        tuple(target_links),
    )


def make_bundle(base, *, target: bool = False, persist: bool = False, connection=None):
    normalized = base.initial_bundle.normalized_result
    if target:
        plan, dependencies, graph, certificates, links = clone_target(
            base, persist=persist, connection=connection
        )
    else:
        plan = base.initial_bundle.plan_version
        dependencies = tuple(base.compilation.compiled_dependencies)
        graph = base.actah_graph
        certificates = tuple(base.certificates)
        links = tuple(base.certificate_dependencies)
    actions = {str(item["action_id"]): "VERIFIED" for item in plan.plan_steps}
    obligations = {
        item.dependency_source_id: (
            "VERIFIED" if item.current_status == "VALID" else item.current_status
        )
        for item in dependencies
        if item.dependency_type == "RELEASE_OBLIGATION"
    }
    if not obligations:
        obligations = {"PLAN_RELEASE": "VERIFIED"}
    return AssuranceBundle(
        plan_version=plan,
        graph=graph,
        dependencies=dependencies,
        certificates=certificates,
        certificate_dependencies=links,
        dependency_completeness_assumption_satisfied=base.compilation.completeness_report.dependency_completeness_assumption_satisfied,
        dependency_compilation_hash=base.compilation.compilation_hash,
        snapshot_id=plan.based_on_snapshot_id,
        snapshot_compatibility={
            "compatible": True,
            "source_snapshot_id": plan.based_on_snapshot_id,
            "target_snapshot_id": plan.based_on_snapshot_id,
            "proof_hash": stable_hash({"snapshot": plan.based_on_snapshot_id}),
            "authority": "STATE_SOURCE",
        },
        policy_bundle_version=normalized.policy_bundle_version or "POLICY_BUNDLE_V1",
        resource_bundle_hash=normalized.resource_bundle_version or "RESOURCE_BUNDLE_V1",
        verifier_versions=dict(normalized.verifier_versions),
        action_catalog_version=stable_hash(normalized.action_catalog),
        confirmation_context={},
        action_verdicts=actions,
        obligation_verdicts=obligations,
        escp_status="PASSED",
        safety_status="approved",
        hitl_status="human_confirmation_not_required",
        final_gate_status="released",
        release_eligibility=True,
        created_at=REVERIFY_TIME,
        state_snapshot=base.initial_bundle.state_snapshot,
    )


def recorded_authority() -> ExistingAuthorityAdapter:
    def full(bundle: AssuranceBundle) -> AuthorityVerificationResult:
        return AuthorityVerificationResult(
            action_verdicts=dict(bundle.action_verdicts),
            obligation_verdicts=dict(bundle.obligation_verdicts),
            dependency_verdicts={
                item.dependency_id: item.current_status for item in bundle.dependencies
            },
            escp_status=bundle.escp_status,
            safety_status=bundle.safety_status,
            hitl_status=bundle.hitl_status,
            final_gate_status=bundle.final_gate_status,
            release_eligibility=bundle.release_eligibility,
            certificate_validity={},
            verifier_calls=len(bundle.action_verdicts)
            + len(bundle.obligation_verdicts),
            escp_calls=1,
            safety_calls=1,
            latency_ms=0.0,
        )

    return ExistingAuthorityAdapter(
        action_verifier=lambda bundle, ids: {
            item: bundle.action_verdicts.get(item, "UNKNOWN") for item in ids
        },
        obligation_verifier=lambda bundle, ids: {
            item: bundle.obligation_verdicts.get(item, "UNKNOWN") for item in ids
        },
        escp_verifier=lambda bundle, _ids: bundle.escp_status,
        safety_verifier=lambda bundle, _verdicts: bundle.safety_status,
        hitl_verifier=lambda bundle: bundle.hitl_status,
        final_gate_verifier=lambda bundle, *_args: (
            bundle.final_gate_status,
            bundle.release_eligibility,
        ),
        full_verifier=full,
    )


__all__ = [
    "REVERIFY_TIME",
    "clone_target",
    "compile_base",
    "make_bundle",
    "recorded_authority",
]
