"""Finite constructor grammar L_CertRep for concrete certificates."""

from __future__ import annotations

from dataclasses import dataclass

from ..errors import CertificateContractError


def _id(value: str, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise CertificateContractError(f"{field} must be a non-empty identifier")


def _unique(values: tuple[str, ...], field: str) -> None:
    if len(values) != len(set(values)):
        raise CertificateContractError(f"{field} IDs must be unique")


@dataclass(frozen=True, slots=True)
class PlanStep:
    step_id: str
    action: str

    def __post_init__(self) -> None:
        _id(self.step_id, "PlanStep.step_id")
        _id(self.action, "PlanStep.action")


@dataclass(frozen=True, slots=True)
class Plan:
    plan_id: str
    steps: tuple[PlanStep, ...]

    def __post_init__(self) -> None:
        _id(self.plan_id, "Plan.plan_id")
        _unique(tuple(item.step_id for item in self.steps), "Plan.steps")


@dataclass(frozen=True, slots=True)
class CausalSupport:
    support_id: str
    supporter_step_id: str
    supported_step_id: str


@dataclass(frozen=True, slots=True)
class Threat:
    threat_id: str
    support_id: str
    threatening_step_id: str


@dataclass(frozen=True, slots=True)
class EvidenceRecord:
    receipt_id: str
    source_id: str
    grant_id: str


@dataclass(frozen=True, slots=True)
class EvidenceSnapshot:
    snapshot_id: str
    source_id: str
    generation: int

    def __post_init__(self) -> None:
        if self.generation < 0:
            raise CertificateContractError("snapshot generation must be non-negative")


@dataclass(frozen=True, slots=True)
class AuthorityGrant:
    grant_id: str
    authority_id: str


@dataclass(frozen=True, slots=True)
class Reservation:
    reservation_id: str
    authority_id: str


@dataclass(frozen=True, slots=True)
class Handle:
    handle_id: str
    occurrence_id: str
    generation: int
    closed: bool = False

    def __post_init__(self) -> None:
        if self.generation < 0:
            raise CertificateContractError("handle generation must be non-negative")


@dataclass(frozen=True, slots=True)
class AuditAnchor:
    anchor_id: str
    witness_id: str


@dataclass(frozen=True, slots=True)
class ProofNode:
    node_id: str
    node_type: str
    dependencies: tuple[str, ...] = ()
    generation_refs: tuple[int, ...] = ()
    snapshot_ids: tuple[str, ...] = ()
    audit_anchor_ids: tuple[str, ...] = ()
    payload: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        _id(self.node_id, "ProofNode.node_id")
        _id(self.node_type, "ProofNode.node_type")
        if any(item < 0 for item in self.generation_refs):
            raise CertificateContractError("proof generation references must be non-negative")
        if len(self.payload) != len({item[0] for item in self.payload}):
            raise CertificateContractError("proof payload keys must be unique")


@dataclass(frozen=True, slots=True)
class ReleaseEpisode:
    episode_id: str
    phase: str
    edge_id: str


@dataclass(frozen=True, slots=True)
class ProofKey:
    key_id: str
    root_node_id: str
    accepted: bool


@dataclass(frozen=True, slots=True)
class CorrelationFacts:
    proof_refers_to_generation: tuple[tuple[str, int], ...] = ()
    receipt_matches_grant: tuple[tuple[str, str], ...] = ()
    proof_uses_snapshot: tuple[tuple[str, str], ...] = ()
    handle_matches_occurrence: tuple[tuple[str, str], ...] = ()
    audit_witness_matches_anchor: tuple[tuple[str, str], ...] = ()
    authority_matches_reservation: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class ConcreteCertificate:
    certificate_id: str
    plan: Plan
    causal_supports: tuple[CausalSupport, ...] = ()
    threats: tuple[Threat, ...] = ()
    evidence_records: tuple[EvidenceRecord, ...] = ()
    evidence_snapshots: tuple[EvidenceSnapshot, ...] = ()
    authority_grants: tuple[AuthorityGrant, ...] = ()
    reservations: tuple[Reservation, ...] = ()
    handles: tuple[Handle, ...] = ()
    audit_anchors: tuple[AuditAnchor, ...] = ()
    proof_nodes: tuple[ProofNode, ...] = ()
    release_episodes: tuple[ReleaseEpisode, ...] = ()
    proof_keys: tuple[ProofKey, ...] = ()
    correlations: CorrelationFacts = CorrelationFacts()
    release_phase: str = "PENDING"

    def __post_init__(self) -> None:
        _id(self.certificate_id, "ConcreteCertificate.certificate_id")
        _id(self.release_phase, "ConcreteCertificate.release_phase")
        collections = {
            "causal_supports": tuple(item.support_id for item in self.causal_supports),
            "threats": tuple(item.threat_id for item in self.threats),
            "evidence_records": tuple(item.receipt_id for item in self.evidence_records),
            "evidence_snapshots": tuple(item.snapshot_id for item in self.evidence_snapshots),
            "authority_grants": tuple(item.grant_id for item in self.authority_grants),
            "reservations": tuple(item.reservation_id for item in self.reservations),
            "handles": tuple(item.handle_id for item in self.handles),
            "audit_anchors": tuple(item.anchor_id for item in self.audit_anchors),
            "proof_nodes": tuple(item.node_id for item in self.proof_nodes),
            "release_episodes": tuple(item.episode_id for item in self.release_episodes),
            "proof_keys": tuple(item.key_id for item in self.proof_keys),
        }
        for field, values in collections.items():
            _unique(values, f"ConcreteCertificate.{field}")
        proof_ids = set(collections["proof_nodes"])
        snapshot_ids = set(collections["evidence_snapshots"])
        anchor_ids = set(collections["audit_anchors"])
        for node in self.proof_nodes:
            if not set(node.dependencies) <= proof_ids:
                raise CertificateContractError("proof DAG has a dangling dependency")
            if not set(node.snapshot_ids) <= snapshot_ids:
                raise CertificateContractError("proof DAG has a dangling snapshot reference")
            if not set(node.audit_anchor_ids) <= anchor_ids:
                raise CertificateContractError("proof DAG has a dangling audit reference")
        if any(item.root_node_id not in proof_ids for item in self.proof_keys):
            raise CertificateContractError("proof key has a dangling root")


__all__ = [
    "AuditAnchor",
    "AuthorityGrant",
    "CausalSupport",
    "ConcreteCertificate",
    "CorrelationFacts",
    "EvidenceRecord",
    "EvidenceSnapshot",
    "Handle",
    "Plan",
    "PlanStep",
    "ProofKey",
    "ProofNode",
    "ReleaseEpisode",
    "Reservation",
    "Threat",
]

