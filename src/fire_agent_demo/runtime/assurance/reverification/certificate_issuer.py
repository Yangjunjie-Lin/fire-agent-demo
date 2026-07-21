"""Issue new derived certificates without mutating or copying old identities."""

from __future__ import annotations

from typing import Any, Callable, Sequence

from ..adapters.plan_adapter import deterministic_id
from ..contracts import (
    ASSURANCE_CERTIFICATE_SCHEMA_VERSION,
    CERTIFICATE_DEPENDENCY_SCHEMA_VERSION,
    AssuranceCertificate,
    CertificateDependency,
)
from ..contracts.common import stable_hash, stable_record_hash, utc_iso
from .contracts import (
    AssuranceBundle,
    CertificateReuseDecision,
    IncrementalVerificationResult,
)
from .enums import ReuseDecision


ISSUER_NAME = "deterministic_safety_assurance_engine"
ISSUER_VERSION = "a_cham_selective_certificate_issuer/1.0.0"


class DerivedCertificateIssuer:
    def __init__(
        self,
        *,
        clock: Callable[[], Any] = lambda: "1970-01-01T00:00:00+00:00",
    ) -> None:
        self.clock = clock

    def issue(
        self,
        *,
        old_bundle: AssuranceBundle,
        new_bundle: AssuranceBundle,
        incremental_result: IncrementalVerificationResult,
        reuse_decisions: Sequence[CertificateReuseDecision],
    ) -> tuple[tuple[AssuranceCertificate, ...], tuple[CertificateDependency, ...]]:
        if (
            new_bundle.plan_version.plan_version_id
            == old_bundle.plan_version.plan_version_id
        ):
            return (), ()
        if incremental_result.incremental_verdict != "VERIFIED":
            return (), ()
        if not incremental_result.release_eligibility:
            return (), ()
        if not incremental_result.dependency_completeness_assumption_satisfied:
            return (), ()
        allowed_by_action = {
            item.target_action_id: item
            for item in reuse_decisions
            if item.target_action_id is not None
            and item.decision is ReuseDecision.REUSE_ALLOWED
        }
        old_by_action = {
            item.action_id: item
            for item in old_bundle.certificates
            if item.certificate_type == "ACTION" and item.action_id is not None
        }
        now = utc_iso(self.clock())
        certificates: list[AssuranceCertificate] = []
        links: list[CertificateDependency] = []
        for step in new_bundle.plan_version.plan_steps:
            action_id = str(step["action_id"])
            step_id = str(step["step_id"])
            scoped_dependencies = tuple(
                item for item in new_bundle.dependencies if item.action_id == action_id
            )
            source_certificate = old_by_action.get(action_id)
            decision = allowed_by_action.get(action_id)
            reused = bool(
                source_certificate
                and decision
                and source_certificate.certificate_id
                in incremental_result.reused_source_certificate_ids
            )
            proof_payload = {
                "schema_version": "a-cham-derived-proof-v1",
                "proof_schema_version": "a-cham-derived-proof-v1",
                "plan_version_id": new_bundle.plan_version.plan_version_id,
                "snapshot_id": new_bundle.snapshot_id,
                "action_id": action_id,
                "plan_step_id": step_id,
                "proof_components_reused": [
                    {
                        "source_certificate_id": source_certificate.certificate_id,
                        "source_certificate_hash": source_certificate.certificate_hash,
                        "reuse_decision_id": decision.decision_id,
                        "proof_fragment_hash": stable_hash(
                            source_certificate.proof_payload
                        ),
                    }
                ]
                if reused and source_certificate and decision
                else [],
                "proof_components_reverified": [
                    {
                        "component_type": "ACTION",
                        "component_id": action_id,
                        "verdict": incremental_result.action_verdicts[action_id],
                    }
                ]
                if not reused
                else [],
                "dependency_ids": sorted(
                    item.dependency_id for item in scoped_dependencies
                ),
                "reverification_run_id": incremental_result.run_id,
                "final_gate_status": incremental_result.final_gate_status,
                "final_gate_reference": {
                    "release_status": incremental_result.final_gate_status,
                    "status": incremental_result.final_gate_status,
                    "reverification_run_id": incremental_result.run_id,
                },
                "verifier_results": {
                    "safety_decision_status": incremental_result.safety_status
                },
            }
            certificate = self._certificate(
                new_bundle=new_bundle,
                certificate_type="ACTION",
                action_id=action_id,
                plan_step_id=step_id,
                dependencies=scoped_dependencies,
                proof_payload=proof_payload,
                release_eligibility="NOT_ELIGIBLE",
                now=now,
                source_certificate=source_certificate if reused else None,
                reuse_decision=decision if reused else None,
                run_id=incremental_result.run_id,
            )
            certificates.append(certificate)
            links.extend(self._links(certificate, scoped_dependencies, now=now))
        plan_dependencies = tuple(new_bundle.dependencies)
        plan_payload = {
            "schema_version": "a-cham-derived-proof-v1",
            "proof_schema_version": "a-cham-derived-proof-v1",
            "plan_version_id": new_bundle.plan_version.plan_version_id,
            "snapshot_id": new_bundle.snapshot_id,
            "action_certificate_ids": [item.certificate_id for item in certificates],
            "proof_components_reused": sorted(
                incremental_result.reused_source_certificate_ids
            ),
            "proof_components_reverified": sorted(
                incremental_result.reverified_action_ids
            ),
            "dependency_ids": sorted(item.dependency_id for item in plan_dependencies),
            "escp_status": incremental_result.escp_status,
            "safety_status": incremental_result.safety_status,
            "hitl_status": incremental_result.hitl_status,
            "final_gate_status": incremental_result.final_gate_status,
            "final_gate_reference": {
                "release_status": incremental_result.final_gate_status,
                "status": incremental_result.final_gate_status,
                "reverification_run_id": incremental_result.run_id,
            },
            "verifier_results": {
                "safety_decision_status": incremental_result.safety_status
            },
            "reverification_run_id": incremental_result.run_id,
        }
        plan_certificate = self._certificate(
            new_bundle=new_bundle,
            certificate_type="PLAN",
            action_id=None,
            plan_step_id=None,
            dependencies=plan_dependencies,
            proof_payload=plan_payload,
            release_eligibility="ELIGIBLE",
            now=now,
            source_certificate=None,
            reuse_decision=None,
            run_id=incremental_result.run_id,
        )
        certificates.append(plan_certificate)
        links.extend(self._links(plan_certificate, plan_dependencies, now=now))
        old_ids = {item.certificate_id for item in old_bundle.certificates}
        if old_ids & {item.certificate_id for item in certificates}:
            raise ValueError("derived certificate reused an old certificate identity")
        return tuple(certificates), tuple(links)

    def _certificate(
        self,
        *,
        new_bundle: AssuranceBundle,
        certificate_type: str,
        action_id: str | None,
        plan_step_id: str | None,
        dependencies: Sequence[Any],
        proof_payload: dict[str, Any],
        release_eligibility: str,
        now: str,
        source_certificate: AssuranceCertificate | None,
        reuse_decision: CertificateReuseDecision | None,
        run_id: str,
    ) -> AssuranceCertificate:
        dependency_hash = stable_hash(
            sorted(item.dependency_hash() for item in dependencies)
        )
        identity = {
            "plan_version_id": new_bundle.plan_version.plan_version_id,
            "certificate_type": certificate_type,
            "action_id": action_id,
            "plan_step_id": plan_step_id,
            "dependency_hash": dependency_hash,
            "reverification_run_id": run_id,
        }
        certificate_id = deterministic_id("CERT", identity)
        payload = {
            "certificate_id": certificate_id,
            "certificate_type": certificate_type,
            "plan_id": new_bundle.plan_version.plan_id,
            "plan_version_id": new_bundle.plan_version.plan_version_id,
            "action_id": action_id,
            "plan_step_id": plan_step_id,
            "verification_status": "VERIFIED",
            "release_eligibility": release_eligibility,
            "issued_by": ISSUER_NAME,
            "verifier_name": "existing_runtime_authority_chain",
            "verifier_version": new_bundle.verifier_versions.get(
                "safety", stable_hash(new_bundle.verifier_versions)
            ),
            "policy_bundle_version": new_bundle.policy_bundle_version,
            "resource_bundle_hash": new_bundle.resource_bundle_hash,
            "snapshot_id": new_bundle.snapshot_id,
            "dependency_hash": dependency_hash,
            "proof_payload": proof_payload,
            "failure_reasons": [],
            "valid_from": now,
            "valid_until": None,
            "revoked_at": None,
            "revocation_reason": None,
            "certificate_hash": "",
            "real_world_execution_allowed": False,
            "schema_version": ASSURANCE_CERTIFICATE_SCHEMA_VERSION,
            "created_at": now,
            "updated_at": now,
            "source": "selective_reverification_certificate_issuer",
            "provenance": {
                "derived_from_certificate_id": source_certificate.certificate_id
                if source_certificate
                else None,
                "proof_fragment_reused_from": source_certificate.certificate_id
                if source_certificate
                else None,
                "reuse_decision_id": reuse_decision.decision_id
                if reuse_decision
                else None,
                "reverification_run_id": run_id,
                "issuer_version": ISSUER_VERSION,
            },
            "metadata": {},
        }
        payload["certificate_hash"] = stable_record_hash(
            payload,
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
        return AssuranceCertificate(**payload)

    @staticmethod
    def _links(
        certificate: AssuranceCertificate, dependencies: Sequence[Any], *, now: str
    ) -> tuple[CertificateDependency, ...]:
        links = []
        for dependency in dependencies:
            identity = {
                "certificate_id": certificate.certificate_id,
                "dependency_id": dependency.dependency_id,
                "dependency_hash": dependency.dependency_hash(),
            }
            links.append(
                CertificateDependency(
                    certificate_dependency_id=deterministic_id("CERTDEP", identity),
                    certificate_id=certificate.certificate_id,
                    dependency_id=dependency.dependency_id,
                    dependency_hash=dependency.dependency_hash(),
                    dependency_status_at_issue=dependency.current_status,
                    source_version_at_issue=dependency.source_version,
                    snapshot_id_at_issue=dependency.snapshot_id,
                    is_critical=dependency.is_hard
                    or dependency.criticality.upper() in {"CRITICAL", "HIGH"},
                    schema_version=CERTIFICATE_DEPENDENCY_SCHEMA_VERSION,
                    created_at=now,
                    updated_at=now,
                    source="selective_reverification_certificate_issuer",
                    provenance={
                        "reverification_run_id": certificate.provenance[
                            "reverification_run_id"
                        ]
                    },
                    metadata={},
                )
            )
        return tuple(links)


__all__ = [
    "ISSUER_NAME",
    "ISSUER_VERSION",
    "DerivedCertificateIssuer",
]
