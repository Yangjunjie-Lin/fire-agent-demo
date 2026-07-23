"""Explicit certificate and CertificateDependency graph projection."""

from __future__ import annotations

from collections.abc import Mapping

from ...contracts import AssuranceCertificate, CertificateDependency, PlanVersion
from ..enums import ACTAHNodeType, ACTAHRelationType, AssuranceStatus, LogicalOperator
from ..hyperedge import ACTAHHyperedge, stable_hyperedge_id
from ..node import ACTAHNode
from .common import node_from_source, payload_for, provenance_from_record


def _certificate_status(certificate: AssuranceCertificate) -> AssuranceStatus:
    if certificate.verification_status == "VERIFIED":
        return AssuranceStatus.VALID
    if (
        certificate.verification_status == "INVALID"
        or certificate.verification_status == "REVOKED"
    ):
        return AssuranceStatus.INVALID
    return AssuranceStatus.UNKNOWN


def certificate_node(
    certificate: AssuranceCertificate,
    plan: PlanVersion,
    *,
    compiled_at: str,
) -> ACTAHNode:
    proof = certificate.proof_payload
    final_reference = proof.get("final_gate_reference") or {}
    return node_from_source(
        node_type=ACTAHNodeType.ASSURANCE_CERTIFICATE,
        canonical_source_id=certificate.certificate_id,
        scene_id=plan.scene_id,
        incident_id=plan.incident_id,
        plan_id=certificate.plan_id,
        plan_version_id=certificate.plan_version_id,
        status=_certificate_status(certificate),
        is_hard=True,
        criticality="HIGH",
        confidence=1.0 if certificate.verification_status == "VERIFIED" else 0.0,
        authority_source=certificate.issued_by,
        valid_from=certificate.valid_from,
        valid_until=certificate.valid_until,
        observed_at=None,
        issued_at=certificate.valid_from,
        revoked_at=certificate.revoked_at,
        source_version=certificate.verifier_version,
        snapshot_id=certificate.snapshot_id,
        provenance=provenance_from_record(
            certificate,
            source_contract_type="AssuranceCertificate",
            source_record_id=certificate.certificate_id,
            source_file_or_repository="AssuranceCertificateRepository",
            compiled_at=compiled_at,
        ),
        payload=payload_for(
            ACTAHNodeType.ASSURANCE_CERTIFICATE,
            certificate_id=certificate.certificate_id,
            certificate_type=certificate.certificate_type,
            plan_version_id=certificate.plan_version_id,
            action_id=certificate.action_id,
            plan_step_id=certificate.plan_step_id,
            verification_status=certificate.verification_status,
            release_eligibility=certificate.release_eligibility,
            issued_by=certificate.issued_by,
            dependency_hash=certificate.dependency_hash,
            final_gate_reference=final_reference,
            safety_decision_status=(proof.get("verifier_results") or {}).get(
                "safety_decision_status"
            ),
            proof_schema_version=proof.get("proof_schema_version"),
        ),
    )


def certificate_identity_edges(
    certificate: AssuranceCertificate,
    certificate_node: ACTAHNode,
    *,
    action_nodes: Mapping[str, ACTAHNode],
    plan_step_nodes: Mapping[str, ACTAHNode],
    compiled_at: str,
) -> tuple[ACTAHHyperedge, ...]:
    target = plan_step_nodes.get(certificate.plan_step_id or "") or action_nodes.get(
        certificate.action_id or ""
    )
    if target is None:
        return ()
    edge_id = stable_hyperedge_id(
        (certificate_node.node_id,),
        (target.node_id,),
        ACTAHRelationType.DEPENDS_ON,
        LogicalOperator.NONE,
        None,
        (certificate.certificate_id,),
    )
    return (
        ACTAHHyperedge(
            hyperedge_id=edge_id,
            source_node_ids=(certificate_node.node_id,),
            target_node_ids=(target.node_id,),
            relation_type=ACTAHRelationType.DEPENDS_ON,
            logical_operator=LogicalOperator.NONE,
            logical_group_id=None,
            threshold_spec=None,
            is_hard=True,
            criticality="HIGH",
            confidence=1.0,
            authority_level=certificate_node.authority_level.value
            if certificate_node.authority_level
            else None,
            valid_from=certificate.valid_from,
            valid_until=certificate.valid_until,
            source_version=certificate.verifier_version,
            snapshot_id=certificate.snapshot_id,
            order_semantics="UNORDERED",
            provenance=provenance_from_record(
                certificate,
                source_contract_type="AssuranceCertificate",
                source_record_id=certificate.certificate_id,
                source_file_or_repository="AssuranceCertificateRepository",
                compiled_at=compiled_at,
            ),
            source_record_ids=(certificate.certificate_id,),
            status=_certificate_status(certificate),
        ),
    )


def certificate_dependency_edge(
    link: CertificateDependency,
    certificate_node: ACTAHNode,
    dependency_node: ACTAHNode,
    *,
    compiled_at: str,
) -> ACTAHHyperedge:
    return ACTAHHyperedge(
        hyperedge_id=stable_hyperedge_id(
            (certificate_node.node_id,),
            (dependency_node.node_id,),
            ACTAHRelationType.DEPENDS_ON,
            LogicalOperator.NONE,
            None,
            (link.certificate_dependency_id,),
        ),
        source_node_ids=(certificate_node.node_id,),
        target_node_ids=(dependency_node.node_id,),
        relation_type=ACTAHRelationType.DEPENDS_ON,
        logical_operator=LogicalOperator.NONE,
        logical_group_id=None,
        threshold_spec=None,
        is_hard=link.is_critical,
        criticality="HIGH" if link.is_critical else "MEDIUM",
        confidence=1.0 if link.dependency_status_at_issue == "VALID" else 0.0,
        authority_level=certificate_node.authority_level.value
        if certificate_node.authority_level
        else None,
        valid_from=None,
        valid_until=None,
        source_version=link.source_version_at_issue,
        snapshot_id=link.snapshot_id_at_issue,
        order_semantics="UNORDERED",
        provenance=provenance_from_record(
            link,
            source_contract_type="CertificateDependency",
            source_record_id=link.certificate_dependency_id,
            source_file_or_repository="CertificateDependencyRepository",
            compiled_at=compiled_at,
            related_record_ids=(link.certificate_id, link.dependency_id),
        ),
        source_record_ids=(link.certificate_dependency_id,),
        status=AssuranceStatus(link.dependency_status_at_issue),
    )


__all__ = [
    "certificate_dependency_edge",
    "certificate_identity_edges",
    "certificate_node",
]
