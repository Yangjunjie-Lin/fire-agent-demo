"""Independent declarative projection of concrete source behaviour to public data.

This module intentionally does not import the feature extractor or the open-product
implementation.  It repeats the declared public quotient as a projection over
concrete certificates, so a shared extractor cannot make an oracle error agree
with the implementation under test.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

from ..canonical import canonical_json
from ..certificate.grammar import ConcreteCertificate, ProofNode
from ..context.arena import ResourceState
from ..contracts import EdgeKey, MovePayload


@dataclass(frozen=True, slots=True)
class PublicCertificateSignature:
    """Public finite certificate facts; proof-node identities never occur here."""

    fields: tuple[tuple[str, object], ...]


@dataclass(frozen=True, slots=True)
class PublicObservationSignature:
    context_id: str
    control_state: str
    resource_ports: tuple[tuple[str, str, int, bool], ...]
    certificate: PublicCertificateSignature


@dataclass(frozen=True, slots=True)
class PublicTransitionSignature:
    source: PublicObservationSignature
    target: PublicObservationSignature
    edge_key: EdgeKey
    requested_ports: tuple[str, ...]


def _proof_descriptors(certificate: ConcreteCertificate) -> tuple[dict[str, str], tuple[str, ...]]:
    nodes = {item.node_id: item for item in certificate.proof_nodes}
    memo: dict[str, str] = {}
    visiting: set[str] = set()

    def describe(node_id: str) -> str:
        if node_id in memo:
            return memo[node_id]
        if node_id in visiting:
            raise ValueError("concrete public projection requires an acyclic proof graph")
        visiting.add(node_id)
        node: ProofNode = nodes[node_id]
        result = canonical_json(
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
        memo[node_id] = result
        return result

    roots = {item.root_node_id for item in certificate.proof_keys}
    for root in sorted(roots):
        describe(root)
    return memo, tuple(sorted(set(memo.values())))


def project_concrete_certificate(certificate: ConcreteCertificate) -> PublicCertificateSignature:
    """Project only declared public certificate facts without feature extraction."""

    descriptors, proof_dag_class = _proof_descriptors(certificate)
    facts = certificate.correlations
    values: dict[str, object] = {
        "release_phase": certificate.release_phase,
        "counter_bound": 3,
        "episode_count": min(len(certificate.release_episodes), 3),
        "plan_shape": tuple(sorted((item.step_id, item.action) for item in certificate.plan.steps)),
        "causal_structure": tuple(
            sorted(
                ("support", item.support_id, item.supporter_step_id, item.supported_step_id)
                for item in certificate.causal_supports
            )
        )
        + tuple(
            sorted(
                ("threat", item.threat_id, item.support_id, item.threatening_step_id)
                for item in certificate.threats
            )
        ),
        "evidence_bindings": tuple(
            sorted((item.receipt_id, item.source_id, item.grant_id) for item in certificate.evidence_records)
        ),
        "snapshots": tuple(
            sorted((item.snapshot_id, item.source_id, item.generation) for item in certificate.evidence_snapshots)
        ),
        "authority_bindings": tuple(
            sorted((item.grant_id, item.authority_id) for item in certificate.authority_grants)
        ),
        "reservations": tuple(
            sorted((item.reservation_id, item.authority_id) for item in certificate.reservations)
        ),
        "handles": tuple(
            sorted((item.handle_id, item.occurrence_id, item.generation, item.closed) for item in certificate.handles)
        ),
        "audit_anchors": tuple(
            sorted((item.anchor_id, item.witness_id) for item in certificate.audit_anchors)
        ),
        "proof_dag_class": proof_dag_class,
        "proof_keys": tuple(
            sorted((item.key_id, descriptors[item.root_node_id], item.accepted) for item in certificate.proof_keys)
        ),
        "proof_refers_to_generation": tuple(
            sorted((descriptors[key], generation) for key, generation in facts.proof_refers_to_generation)
        ),
        "receipt_matches_grant": tuple(sorted(set(facts.receipt_matches_grant))),
        "proof_uses_snapshot": tuple(
            sorted((descriptors[key], snapshot) for key, snapshot in facts.proof_uses_snapshot)
        ),
        "handle_matches_occurrence": tuple(sorted(set(facts.handle_matches_occurrence))),
        "audit_witness_matches_anchor": tuple(
            sorted((descriptors[key], anchor) for key, anchor in facts.audit_witness_matches_anchor)
        ),
        "authority_matches_reservation": tuple(
            sorted(set(facts.authority_matches_reservation))
        ),
    }
    return PublicCertificateSignature(tuple(sorted(values.items())))


def _resource_ports(resources: ResourceState) -> tuple[tuple[str, str, int, bool], ...]:
    return tuple(
        (item.resource_id, item.kind.value, item.generation, item.available)
        for item in resources
    )


def project_concrete_state(
    context_id: str, control_state: str, resources: ResourceState, certificate: ConcreteCertificate
) -> PublicObservationSignature:
    return PublicObservationSignature(
        context_id=context_id,
        control_state=control_state,
        resource_ports=_resource_ports(resources),
        certificate=project_concrete_certificate(certificate),
    )


def project_concrete_configuration(configuration: object) -> PublicObservationSignature:
    source = getattr(configuration, "source")
    return project_concrete_state(
        source.context_id,
        source.control_state,
        source.resources,
        getattr(configuration, "certificate"),
    )


def requested_ports(payload: MovePayload) -> tuple[str, ...]:
    return tuple(
        field.name
        for field in fields(payload)
        if getattr(payload, field.name) is not None
    )


def project_concrete_transition(edge: object) -> PublicTransitionSignature:
    return PublicTransitionSignature(
        source=project_concrete_configuration(getattr(edge, "source")),
        target=project_concrete_configuration(getattr(edge, "target")),
        edge_key=getattr(edge, "edge_key"),
        requested_ports=requested_ports(getattr(edge, "payload")),
    )


__all__ = [
    "PublicCertificateSignature",
    "PublicObservationSignature",
    "PublicTransitionSignature",
    "project_concrete_certificate",
    "project_concrete_configuration",
    "project_concrete_state",
    "project_concrete_transition",
    "requested_ports",
]
