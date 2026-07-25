from __future__ import annotations

from dataclasses import replace

import pytest

from fire_agent_demo.research.a_cham_cccs.certificate.grammar import (
    AuditAnchor,
    AuthorityGrant,
    ConcreteCertificate,
    CorrelationFacts,
    EvidenceRecord,
    EvidenceSnapshot,
    Handle,
    Plan,
    PlanStep,
    ProofKey,
    ProofNode,
    Reservation,
)
from fire_agent_demo.research.a_cham_cccs.certificate.transitions import (
    CertificateTransitionRule,
)
from fire_agent_demo.research.a_cham_cccs.context.syntax import (
    ContextControlState,
    ContextProgram,
    ContextTransition,
)
from fire_agent_demo.research.a_cham_cccs.contracts import EdgeKey, MovePayload
from fire_agent_demo.research.a_cham_cccs.enums import MoveKind, Owner


FULL_PAYLOAD = MovePayload(
    authority_token="authority-A",
    evidence_receipt="receipt-A",
    reservation_handle="reservation-A",
    proof_port="proof-key-A",
    snapshot_capability="snapshot-A",
    audit_anchor="anchor-A",
)


def certificate_fixture(**changes) -> ConcreteCertificate:
    certificate = ConcreteCertificate(
        certificate_id="certificate-A",
        plan=Plan("plan-A", (PlanStep("step-A", "inspect"),)),
        evidence_records=(EvidenceRecord("receipt-A", "sensor-A", "grant-A"),),
        evidence_snapshots=(EvidenceSnapshot("snapshot-A", "sensor-A", 2),),
        authority_grants=(AuthorityGrant("grant-A", "authority-A"),),
        reservations=(Reservation("reservation-A", "authority-A"),),
        handles=(Handle("handle-A", "occurrence-A", 2),),
        audit_anchors=(AuditAnchor("anchor-A", "witness-A"),),
        proof_nodes=(
            ProofNode(
                node_id="local-root",
                node_type="CHECK",
                generation_refs=(2,),
                snapshot_ids=("snapshot-A",),
                audit_anchor_ids=("anchor-A",),
                payload=(("predicate", "safe"),),
            ),
        ),
        proof_keys=(ProofKey("proof-key-A", "local-root", True),),
        correlations=CorrelationFacts(
            proof_refers_to_generation=(("local-root", 2),),
            receipt_matches_grant=(("receipt-A", "grant-A"),),
            proof_uses_snapshot=(("local-root", "snapshot-A"),),
            handle_matches_occurrence=(("handle-A", "occurrence-A"),),
            audit_witness_matches_anchor=(("local-root", "anchor-A"),),
            authority_matches_reservation=(("grant-A", "reservation-A"),),
        ),
    )
    return replace(certificate, **changes)


def edge_key(transition: ContextTransition) -> EdgeKey:
    return EdgeKey(
        owner=transition.owner,
        phase=transition.phase,
        move_schema=transition.move_kind,
        outcome_class=transition.outcome_class,
        public_observation=transition.public_observation,
        normative_effect_type=transition.normative_effect_type,
        target_type=transition.target_type,
    )


def rule_for(
    transition: ContextTransition, *, require_certificate_ports: bool = False
) -> CertificateTransitionRule:
    required = {
        "required_authority_id": "authority-A",
        "required_receipt_source_id": "sensor-A",
        "required_reservation_id": "reservation-A",
        "required_proof_key": "proof-key-A",
        "required_proof_generation": 2,
        "required_snapshot_id": "snapshot-A",
        "required_audit_anchor": "anchor-A",
    } if require_certificate_ports else {}
    return CertificateTransitionRule(
        rule_id=f"rule:{transition.transition_id}",
        edge_key=edge_key(transition),
        next_release_phase="READY",
        dispatch_target="certified-dispatch",
        constructor_branch="checked",
        **required,
    )


def one_move_program(
    context_id: str,
    move: MoveKind,
    owner: Owner,
    transition_id: str,
    *,
    payload: MovePayload = MovePayload(),
) -> ContextProgram:
    return ContextProgram(
        context_id=context_id,
        states=(ContextControlState("start"), ContextControlState("done", terminal=True)),
        initial_state="start",
        resources=(),
        transitions=(
            ContextTransition(
                transition_id=transition_id,
                source_state="start",
                target_state="done",
                owner=owner,
                move_kind=move,
                phase="CERTIFICATION",
                outcome_class="SUCCESS",
                public_observation=f"observed:{transition_id}",
                normative_effect_type=f"effect:{transition_id}",
                target_type="CERTIFICATE",
                payload=payload,
            ),
        ),
    )


@pytest.fixture
def certificate() -> ConcreteCertificate:
    return certificate_fixture()

