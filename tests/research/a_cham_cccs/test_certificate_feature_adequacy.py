from dataclasses import replace

from fire_agent_demo.research.a_cham_cccs.certificate.features import (
    extract_certificate_features,
)
from fire_agent_demo.research.a_cham_cccs.certificate.grammar import (
    AuthorityGrant,
    EvidenceRecord,
    Handle,
    ProofNode,
    Reservation,
)
from fire_agent_demo.research.a_cham_cccs.certificate.transitions import (
    check_feature_adequacy,
)
from fire_agent_demo.research.a_cham_cccs.enums import MoveKind, Owner

from .conftest import FULL_PAYLOAD, one_move_program, rule_for


def _renamed(certificate, old="local-root", new="renamed-root"):
    node = replace(certificate.proof_nodes[0], node_id=new)
    key = replace(certificate.proof_keys[0], root_node_id=new)
    facts = replace(
        certificate.correlations,
        proof_refers_to_generation=((new, 2),),
        proof_uses_snapshot=((new, "snapshot-A"),),
        audit_witness_matches_anchor=((new, "anchor-A"),),
    )
    return replace(certificate, proof_nodes=(node,), proof_keys=(key,), correlations=facts)


def test_alpha_renaming_and_redundant_nodes_do_not_change_feature(certificate):
    renamed = _renamed(certificate)
    redundant = replace(
        certificate,
        proof_nodes=(
            *certificate.proof_nodes,
            ProofNode("unused", "COMMENT", payload=(("text", "irrelevant"),)),
        ),
    )
    assert extract_certificate_features(renamed) == extract_certificate_features(certificate)
    assert extract_certificate_features(redundant) == extract_certificate_features(certificate)


def test_generation_source_authority_and_handle_identity_are_not_erased(certificate):
    generation = replace(
        certificate,
        proof_nodes=(replace(certificate.proof_nodes[0], generation_refs=(3,)),),
        correlations=replace(
            certificate.correlations, proof_refers_to_generation=(("local-root", 3),)
        ),
    )
    source = replace(
        certificate,
        evidence_records=(EvidenceRecord("receipt-A", "sensor-B", "grant-A"),),
    )
    authority = replace(
        certificate,
        authority_grants=(AuthorityGrant("grant-A", "authority-B"),),
        reservations=(Reservation("reservation-A", "authority-B"),),
    )
    stale_handle = replace(
        certificate, handles=(Handle("handle-A", "occurrence-A", 1),)
    )
    baseline = extract_certificate_features(certificate)
    assert extract_certificate_features(generation) != baseline
    assert extract_certificate_features(source) != baseline
    assert extract_certificate_features(authority) != baseline
    assert extract_certificate_features(stale_handle) != baseline


def test_dag_sharing_representation_does_not_change_semantic_feature(certificate):
    leaf = ProofNode("leaf-1", "FACT", payload=(("fact", "x"),))
    shared_root = replace(certificate.proof_nodes[0], dependencies=("leaf-1", "leaf-1"))
    shared = replace(certificate, proof_nodes=(leaf, shared_root))
    duplicate = replace(
        certificate,
        proof_nodes=(
            leaf,
            replace(leaf, node_id="leaf-2"),
            replace(certificate.proof_nodes[0], dependencies=("leaf-1", "leaf-2")),
        ),
    )
    assert extract_certificate_features(shared) == extract_certificate_features(duplicate)


def test_concrete_and_feature_transition_systems_are_adequate(certificate):
    program = one_move_program(
        "ports", MoveKind.REPAIR, Owner.SYSTEM, "repair", payload=FULL_PAYLOAD
    )
    rule = rule_for(program.transitions[0], require_certificate_ports=True)
    bad_payload = replace(FULL_PAYLOAD, authority_token="authority-B")
    mismatches = check_feature_adequacy(
        (certificate,), (rule,), (FULL_PAYLOAD, bad_payload)
    )
    assert mismatches == ()
