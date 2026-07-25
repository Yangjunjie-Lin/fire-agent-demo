"""Deterministic bounded semantic instances shared by tests and benchmarks."""

from __future__ import annotations

from dataclasses import dataclass

from .certificate.grammar import (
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
from .certificate.transitions import CertificateTransitionRule
from .context.syntax import (
    ContextControlState,
    ContextProgram,
    ContextTransition,
    ResourceDeclaration,
    ResourceRef,
)
from .contracts import EdgeKey, MovePayload
from .enums import MoveKind, Owner, ResourceKind


@dataclass(frozen=True, slots=True)
class SmallSemanticInstance:
    instance_id: str
    domain: str
    programs: tuple[ContextProgram, ...]
    initial_certificate: ConcreteCertificate
    rules: tuple[CertificateTransitionRule, ...]


def _edge_key(transition: ContextTransition) -> EdgeKey:
    return EdgeKey(
        transition.owner,
        transition.phase,
        transition.move_kind,
        transition.outcome_class,
        transition.public_observation,
        transition.normative_effect_type,
        transition.target_type,
    )


def _certificate(prefix: str, action: str) -> tuple[ConcreteCertificate, MovePayload]:
    authority = f"{prefix}-authority"
    grant = f"{prefix}-grant"
    receipt = f"{prefix}-receipt"
    source = f"{prefix}-source"
    reservation = f"{prefix}-reservation"
    handle = f"{prefix}-handle"
    occurrence = f"{prefix}-occurrence"
    snapshot = f"{prefix}-snapshot"
    anchor = f"{prefix}-anchor"
    root = f"{prefix}-proof-root"
    proof_key = f"{prefix}-proof-key"
    certificate = ConcreteCertificate(
        certificate_id=f"{prefix}-certificate",
        plan=Plan(f"{prefix}-plan", (PlanStep(f"{prefix}-step", action),)),
        evidence_records=(EvidenceRecord(receipt, source, grant),),
        evidence_snapshots=(EvidenceSnapshot(snapshot, source, 1),),
        authority_grants=(AuthorityGrant(grant, authority),),
        reservations=(Reservation(reservation, authority),),
        handles=(Handle(handle, occurrence, 1),),
        audit_anchors=(AuditAnchor(anchor, f"{prefix}-witness"),),
        proof_nodes=(
            ProofNode(
                root,
                "SAFETY_CHECK",
                generation_refs=(1,),
                snapshot_ids=(snapshot,),
                audit_anchor_ids=(anchor,),
                payload=(("domain_action", action),),
            ),
        ),
        proof_keys=(ProofKey(proof_key, root, True),),
        correlations=CorrelationFacts(
            proof_refers_to_generation=((root, 1),),
            receipt_matches_grant=((receipt, grant),),
            proof_uses_snapshot=((root, snapshot),),
            handle_matches_occurrence=((handle, occurrence),),
            audit_witness_matches_anchor=((root, anchor),),
            authority_matches_reservation=((grant, reservation),),
        ),
    )
    payload = MovePayload(
        authority_token=authority,
        evidence_receipt=receipt,
        reservation_handle=reservation,
        proof_port=proof_key,
        snapshot_capability=snapshot,
        audit_anchor=anchor,
    )
    return certificate, payload


def _transition(
    transition_id: str,
    source: str,
    target: str,
    owner: Owner,
    move: MoveKind,
    *,
    payload: MovePayload = MovePayload(),
    consumes: tuple[ResourceRef, ...] = (),
    produces: tuple[ResourceRef, ...] = (),
) -> ContextTransition:
    return ContextTransition(
        transition_id=transition_id,
        source_state=source,
        target_state=target,
        owner=owner,
        move_kind=move,
        phase="RESIDUAL_PLANNING",
        outcome_class="ADMISSIBLE",
        public_observation=f"observation:{transition_id}",
        normative_effect_type=f"effect:{transition_id}",
        target_type="CERTIFICATE",
        payload=payload,
        consumes=consumes,
        produces=produces,
    )


def _instance(
    *, instance_id: str, domain: str, prefix: str, action: str
) -> SmallSemanticInstance:
    certificate, payload = _certificate(prefix, action)
    authority_resource = f"{prefix}-authority-resource"
    receipt_resource = f"{prefix}-receipt-resource"
    transitions = (
        _transition(
            f"{prefix}-policy-request",
            "await-policy",
            "await-legal-input",
            Owner.POLICY,
            MoveKind.PUBLIC_POLICY_REQUEST,
        ),
        _transition(
            f"{prefix}-legal-input",
            "await-legal-input",
            "await-outcome",
            Owner.ENVIRONMENT_ASSUMPTION,
            MoveKind.LEGAL_ENVIRONMENT_INPUT,
        ),
        _transition(
            f"{prefix}-outcome",
            "await-outcome",
            "repairable",
            Owner.UNCONTROLLABLE_OUTCOME,
            MoveKind.UNCONTROLLABLE_OUTCOME,
        ),
        _transition(
            f"{prefix}-repair",
            "repairable",
            "repaired",
            Owner.SYSTEM,
            MoveKind.REPAIR,
            payload=payload,
            consumes=(
                ResourceRef(authority_resource, 0),
                ResourceRef(receipt_resource, 0),
            ),
            produces=(ResourceRef(authority_resource, 1),),
        ),
        _transition(
            f"{prefix}-close",
            "repaired",
            "closed",
            Owner.SYSTEM,
            MoveKind.CLOSE,
            consumes=(ResourceRef(authority_resource, 1),),
        ),
    )
    program = ContextProgram(
        context_id=f"{prefix}-context",
        states=tuple(
            ContextControlState(item, terminal=item == "closed")
            for item in (
                "await-policy",
                "await-legal-input",
                "await-outcome",
                "repairable",
                "repaired",
                "closed",
            )
        ),
        initial_state="await-policy",
        resources=(
            ResourceDeclaration(authority_resource, ResourceKind.AUTHORITY_TOKEN),
            ResourceDeclaration(receipt_resource, ResourceKind.EVIDENCE_RECEIPT),
        ),
        transitions=transitions,
    )
    rules = []
    for transition in transitions:
        requirements = {}
        if transition.move_kind is MoveKind.REPAIR:
            requirements = {
                "required_authority_id": payload.authority_token,
                "required_receipt_source_id": certificate.evidence_records[0].source_id,
                "required_reservation_id": payload.reservation_handle,
                "required_proof_key": payload.proof_port,
                "required_proof_generation": 1,
                "required_snapshot_id": payload.snapshot_capability,
                "required_audit_anchor": payload.audit_anchor,
            }
        rules.append(
            CertificateTransitionRule(
                rule_id=f"rule:{transition.transition_id}",
                edge_key=_edge_key(transition),
                next_release_phase="READY",
                dispatch_target=f"{prefix}-dispatch",
                constructor_branch="checked",
                **requirements,
            )
        )
    return SmallSemanticInstance(
        instance_id=instance_id,
        domain=domain,
        programs=(program,),
        initial_certificate=certificate,
        rules=tuple(rules),
    )


def correctness_small_instances() -> tuple[SmallSemanticInstance, ...]:
    return (
        _instance(
            instance_id="fire-residual-001",
            domain="fire_emergency_residual_planning",
            prefix="fire",
            action="isolate energized fire zone and preserve evacuation egress",
        ),
        _instance(
            instance_id="robot-lockout-001",
            domain="industrial_robot_mission_residual_planning",
            prefix="robot",
            action="retract manipulator after cell lockout and tool-state verification",
        ),
    )


__all__ = ["SmallSemanticInstance", "correctness_small_instances"]

