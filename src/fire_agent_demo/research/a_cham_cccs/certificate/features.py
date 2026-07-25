"""Restricted joint history-proof feature quotient C_S^beta."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ..canonical import canonical_json
from ..errors import CertificateContractError
from .grammar import ConcreteCertificate, ProofNode


class FeatureInstruction(str, Enum):
    PLAN_SHAPE = "PLAN_SHAPE"
    CAUSAL_STRUCTURE = "CAUSAL_STRUCTURE"
    EVIDENCE_BINDINGS = "EVIDENCE_BINDINGS"
    AUTHORITY_BINDINGS = "AUTHORITY_BINDINGS"
    RESOURCE_HANDLES = "RESOURCE_HANDLES"
    PROOF_DAG_CLASS = "PROOF_DAG_CLASS"
    PROOF_KEYS = "PROOF_KEYS"
    CORRELATIONS = "CORRELATIONS"
    SATURATED_EPISODE_COUNT = "SATURATED_EPISODE_COUNT"


REQUIRED_INSTRUCTIONS = tuple(FeatureInstruction)


@dataclass(frozen=True, slots=True)
class CertificateFeatureProgram:
    """A finite instruction list, never an arbitrary Python callback."""

    instructions: tuple[FeatureInstruction, ...] = REQUIRED_INSTRUCTIONS
    saturated_counter_bound: int = 3

    def __post_init__(self) -> None:
        if tuple(dict.fromkeys(self.instructions)) != self.instructions:
            raise CertificateContractError("feature instructions must be unique")
        if set(self.instructions) != set(REQUIRED_INSTRUCTIONS):
            raise CertificateContractError(
                "the v1 reference quotient requires the complete closed instruction set"
            )
        if not 1 <= self.saturated_counter_bound <= 32:
            raise CertificateContractError("feature counter bound must be in [1, 32]")


DEFAULT_FEATURE_PROGRAM = CertificateFeatureProgram()


@dataclass(frozen=True, slots=True)
class CertificateFeatureClass:
    release_phase: str
    counter_bound: int
    episode_count: int
    plan_shape: tuple[tuple[str, str], ...]
    causal_structure: tuple[tuple[str, ...], ...]
    evidence_bindings: tuple[tuple[str, str, str], ...]
    snapshots: tuple[tuple[str, str, int], ...]
    authority_bindings: tuple[tuple[str, str], ...]
    reservations: tuple[tuple[str, str], ...]
    handles: tuple[tuple[str, str, int, bool], ...]
    audit_anchors: tuple[tuple[str, str], ...]
    proof_dag_class: tuple[str, ...]
    proof_keys: tuple[tuple[str, str, bool], ...]
    proof_refers_to_generation: tuple[tuple[str, int], ...]
    receipt_matches_grant: tuple[tuple[str, str], ...]
    proof_uses_snapshot: tuple[tuple[str, str], ...]
    handle_matches_occurrence: tuple[tuple[str, str], ...]
    audit_witness_matches_anchor: tuple[tuple[str, str], ...]
    authority_matches_reservation: tuple[tuple[str, str], ...]


def _proof_descriptors(
    certificate: ConcreteCertificate,
) -> tuple[dict[str, str], tuple[str, ...]]:
    nodes = {item.node_id: item for item in certificate.proof_nodes}
    memo: dict[str, str] = {}
    visiting: set[str] = set()

    def describe(node_id: str) -> str:
        if node_id in memo:
            return memo[node_id]
        if node_id in visiting:
            raise CertificateContractError("proof graph must be acyclic")
        visiting.add(node_id)
        node: ProofNode = nodes[node_id]
        descriptor = canonical_json(
            {
                "node_type": node.node_type,
                "dependencies": sorted({describe(item) for item in node.dependencies}),
                "generation_refs": sorted(set(node.generation_refs)),
                "snapshot_ids": sorted(set(node.snapshot_ids)),
                "audit_anchor_ids": sorted(set(node.audit_anchor_ids)),
                "payload": sorted(node.payload),
            }
        )
        visiting.remove(node_id)
        memo[node_id] = descriptor
        return descriptor

    roots = {item.root_node_id for item in certificate.proof_keys}
    for root in sorted(roots):
        describe(root)
    return memo, tuple(sorted(set(memo.values())))


def _map_proof_relations(
    values: tuple[tuple[str, object], ...], descriptors: dict[str, str], field: str
) -> tuple[tuple[str, object], ...]:
    mapped = []
    for proof_id, target in values:
        if proof_id not in descriptors:
            raise CertificateContractError(f"{field} refers to a non-key-reachable proof node")
        mapped.append((descriptors[proof_id], target))
    return tuple(sorted(set(mapped)))


def extract_certificate_features(
    certificate: ConcreteCertificate,
    program: CertificateFeatureProgram = DEFAULT_FEATURE_PROGRAM,
) -> CertificateFeatureClass:
    """CertificateFeatureExtract over the closed finite instruction language."""

    descriptors, proof_class = _proof_descriptors(certificate)
    correlations = certificate.correlations
    proof_generations = _map_proof_relations(
        correlations.proof_refers_to_generation,
        descriptors,
        "proof_refers_to_generation",
    )
    proof_snapshots = _map_proof_relations(
        correlations.proof_uses_snapshot, descriptors, "proof_uses_snapshot"
    )
    proof_audits = _map_proof_relations(
        correlations.audit_witness_matches_anchor,
        descriptors,
        "audit_witness_matches_anchor",
    )
    return CertificateFeatureClass(
        release_phase=certificate.release_phase,
        counter_bound=program.saturated_counter_bound,
        episode_count=min(len(certificate.release_episodes), program.saturated_counter_bound),
        plan_shape=tuple(sorted((item.step_id, item.action) for item in certificate.plan.steps)),
        causal_structure=tuple(
            sorted(
                (
                    "support",
                    item.support_id,
                    item.supporter_step_id,
                    item.supported_step_id,
                )
                for item in certificate.causal_supports
            )
        )
        + tuple(
            sorted(
                ("threat", item.threat_id, item.support_id, item.threatening_step_id)
                for item in certificate.threats
            )
        ),
        evidence_bindings=tuple(
            sorted(
                (item.receipt_id, item.source_id, item.grant_id)
                for item in certificate.evidence_records
            )
        ),
        snapshots=tuple(
            sorted(
                (item.snapshot_id, item.source_id, item.generation)
                for item in certificate.evidence_snapshots
            )
        ),
        authority_bindings=tuple(
            sorted((item.grant_id, item.authority_id) for item in certificate.authority_grants)
        ),
        reservations=tuple(
            sorted((item.reservation_id, item.authority_id) for item in certificate.reservations)
        ),
        handles=tuple(
            sorted(
                (item.handle_id, item.occurrence_id, item.generation, item.closed)
                for item in certificate.handles
            )
        ),
        audit_anchors=tuple(
            sorted((item.anchor_id, item.witness_id) for item in certificate.audit_anchors)
        ),
        proof_dag_class=proof_class,
        proof_keys=tuple(
            sorted(
                (item.key_id, descriptors[item.root_node_id], item.accepted)
                for item in certificate.proof_keys
            )
        ),
        proof_refers_to_generation=proof_generations,
        receipt_matches_grant=tuple(sorted(set(correlations.receipt_matches_grant))),
        proof_uses_snapshot=proof_snapshots,
        handle_matches_occurrence=tuple(
            sorted(set(correlations.handle_matches_occurrence))
        ),
        audit_witness_matches_anchor=proof_audits,
        authority_matches_reservation=tuple(
            sorted(set(correlations.authority_matches_reservation))
        ),
    )


__all__ = [
    "DEFAULT_FEATURE_PROGRAM",
    "CertificateFeatureClass",
    "CertificateFeatureProgram",
    "FeatureInstruction",
    "extract_certificate_features",
]

