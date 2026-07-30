"""Concrete and finite-feature certificate transition systems."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..contracts import EdgeKey, MovePayload
from .features import (
    DEFAULT_FEATURE_PROGRAM,
    CertificateFeatureClass,
    CertificateFeatureProgram,
    extract_certificate_features,
)
from .grammar import ConcreteCertificate, ReleaseEpisode


@dataclass(frozen=True, slots=True)
class CertificateTransitionRule:
    rule_id: str
    edge_key: EdgeKey
    next_release_phase: str
    dispatch_target: str
    constructor_branch: str
    required_authority_id: str | None = None
    required_receipt_source_id: str | None = None
    required_reservation_id: str | None = None
    required_handle_id: str | None = None
    required_handle_generation: int | None = None
    required_occurrence_id: str | None = None
    required_proof_key: str | None = None
    required_proof_generation: int | None = None
    required_snapshot_id: str | None = None
    required_audit_anchor: str | None = None
    saturated_counter_bound: int = 3


def _matching_grants(certificate: ConcreteCertificate, authority_id: str) -> set[str]:
    return {
        item.grant_id
        for item in certificate.authority_grants
        if item.authority_id == authority_id
    }


def concrete_rule_applicable(
    certificate: ConcreteCertificate,
    rule: CertificateTransitionRule,
    payload: MovePayload,
) -> bool:
    grants = (
        _matching_grants(certificate, rule.required_authority_id)
        if rule.required_authority_id is not None
        else {item.grant_id for item in certificate.authority_grants}
    )
    if rule.required_authority_id is not None and (
        payload.authority_token != rule.required_authority_id or not grants
    ):
        return False
    if rule.required_receipt_source_id is not None:
        receipts = {
            item.receipt_id: item
            for item in certificate.evidence_records
            if item.source_id == rule.required_receipt_source_id and item.grant_id in grants
        }
        if payload.evidence_receipt not in receipts:
            return False
        if (payload.evidence_receipt, receipts[payload.evidence_receipt].grant_id) not in set(
            certificate.correlations.receipt_matches_grant
        ):
            return False
    if rule.required_reservation_id is not None:
        reservations = {
            item.reservation_id: item.authority_id for item in certificate.reservations
        }
        if rule.required_reservation_id not in reservations:
            return False
        if payload.reservation_handle != rule.required_reservation_id:
            return False
        if not any(
            (grant_id, rule.required_reservation_id)
            in set(certificate.correlations.authority_matches_reservation)
            for grant_id in grants
        ):
            return False
    if rule.required_handle_id is not None:
        handles = {item.handle_id: item for item in certificate.handles}
        handle = handles.get(rule.required_handle_id)
        if (
            handle is None
            or handle.closed
            or payload.reservation_handle != rule.required_handle_id
            or handle.generation != rule.required_handle_generation
            or handle.occurrence_id != rule.required_occurrence_id
            or (handle.handle_id, handle.occurrence_id)
            not in set(certificate.correlations.handle_matches_occurrence)
        ):
            return False
    if rule.required_proof_key is not None:
        keys = {item.key_id: item for item in certificate.proof_keys}
        key = keys.get(rule.required_proof_key)
        if key is None or not key.accepted or payload.proof_port != key.key_id:
            return False
        if rule.required_proof_generation is not None and (
            (key.root_node_id, rule.required_proof_generation)
            not in set(certificate.correlations.proof_refers_to_generation)
        ):
            return False
        if rule.required_snapshot_id is not None and (
            (key.root_node_id, rule.required_snapshot_id)
            not in set(certificate.correlations.proof_uses_snapshot)
        ):
            return False
        if rule.required_audit_anchor is not None and (
            (key.root_node_id, rule.required_audit_anchor)
            not in set(certificate.correlations.audit_witness_matches_anchor)
        ):
            return False
    if rule.required_snapshot_id is not None and (
        payload.snapshot_capability != rule.required_snapshot_id
    ):
        return False
    if rule.required_audit_anchor is not None and payload.audit_anchor != rule.required_audit_anchor:
        return False
    return True


def apply_concrete_rule(
    certificate: ConcreteCertificate,
    rule: CertificateTransitionRule,
    payload: MovePayload,
) -> ConcreteCertificate:
    if not concrete_rule_applicable(certificate, rule, payload):
        raise ValueError(f"certificate rule {rule.rule_id} is not applicable")
    episodes = certificate.release_episodes
    if len(episodes) < rule.saturated_counter_bound:
        episode = ReleaseEpisode(
            episode_id=f"episode:{rule.rule_id}:{len(episodes)}",
            phase=rule.next_release_phase,
            edge_id=rule.rule_id,
        )
        episodes = (*episodes, episode)
    return replace(
        certificate,
        release_phase=rule.next_release_phase,
        release_episodes=episodes,
    )


def feature_rule_applicable(
    feature: CertificateFeatureClass,
    rule: CertificateTransitionRule,
    payload: MovePayload,
) -> bool:
    if feature.counter_bound != rule.saturated_counter_bound:
        return False
    grants = {
        grant_id
        for grant_id, authority_id in feature.authority_bindings
        if rule.required_authority_id is None or authority_id == rule.required_authority_id
    }
    if rule.required_authority_id is not None and (
        payload.authority_token != rule.required_authority_id or not grants
    ):
        return False
    if rule.required_receipt_source_id is not None:
        receipts = {
            receipt_id: grant_id
            for receipt_id, source_id, grant_id in feature.evidence_bindings
            if source_id == rule.required_receipt_source_id and grant_id in grants
        }
        if payload.evidence_receipt not in receipts or (
            payload.evidence_receipt,
            receipts.get(payload.evidence_receipt, ""),
        ) not in set(feature.receipt_matches_grant):
            return False
    if rule.required_reservation_id is not None:
        reservations = dict(feature.reservations)
        if (
            payload.reservation_handle != rule.required_reservation_id
            or rule.required_reservation_id not in reservations
            or not any(
                (grant_id, rule.required_reservation_id)
                in set(feature.authority_matches_reservation)
                for grant_id in grants
            )
        ):
            return False
    if rule.required_handle_id is not None:
        handles = {
            handle_id: (occurrence, generation, closed)
            for handle_id, occurrence, generation, closed in feature.handles
        }
        handle = handles.get(rule.required_handle_id)
        if (
            handle is None
            or handle[2]
            or payload.reservation_handle != rule.required_handle_id
            or handle[0] != rule.required_occurrence_id
            or handle[1] != rule.required_handle_generation
            or (rule.required_handle_id, handle[0])
            not in set(feature.handle_matches_occurrence)
        ):
            return False
    if rule.required_proof_key is not None:
        keys = {key_id: (root, accepted) for key_id, root, accepted in feature.proof_keys}
        key = keys.get(rule.required_proof_key)
        if key is None or not key[1] or payload.proof_port != rule.required_proof_key:
            return False
        if rule.required_proof_generation is not None and (
            (key[0], rule.required_proof_generation)
            not in set(feature.proof_refers_to_generation)
        ):
            return False
        if rule.required_snapshot_id is not None and (
            (key[0], rule.required_snapshot_id) not in set(feature.proof_uses_snapshot)
        ):
            return False
        if rule.required_audit_anchor is not None and (
            (key[0], rule.required_audit_anchor)
            not in set(feature.audit_witness_matches_anchor)
        ):
            return False
    if rule.required_snapshot_id is not None and (
        payload.snapshot_capability != rule.required_snapshot_id
    ):
        return False
    if rule.required_audit_anchor is not None and payload.audit_anchor != rule.required_audit_anchor:
        return False
    return True


def apply_feature_rule(
    feature: CertificateFeatureClass,
    rule: CertificateTransitionRule,
    payload: MovePayload,
) -> CertificateFeatureClass:
    if not feature_rule_applicable(feature, rule, payload):
        raise ValueError(f"feature rule {rule.rule_id} is not applicable")
    return replace(
        feature,
        release_phase=rule.next_release_phase,
        episode_count=min(feature.episode_count + 1, feature.counter_bound),
    )


@dataclass(frozen=True, slots=True)
class AdequacyMismatch:
    certificate_id: str
    rule_id: str
    dimension: str


@dataclass(frozen=True, slots=True)
class TransitionObservation:
    owner: object
    enabled: bool
    public_observation: str | None
    dispatch_target: str | None
    constructor_branch: str | None
    proof_key_applicable: bool
    checker_acceptance: bool


def _concrete_observation(
    certificate: ConcreteCertificate,
    rule: CertificateTransitionRule,
    payload: MovePayload,
) -> TransitionObservation:
    proof_key_applicable = rule.required_proof_key is None or any(
        item.key_id == rule.required_proof_key
        and item.accepted
        and payload.proof_port == item.key_id
        for item in certificate.proof_keys
    )
    enabled = concrete_rule_applicable(certificate, rule, payload)
    return TransitionObservation(
        owner=rule.edge_key.owner,
        enabled=enabled,
        public_observation=rule.edge_key.public_observation if enabled else None,
        dispatch_target=rule.dispatch_target if enabled else None,
        constructor_branch=rule.constructor_branch if enabled else None,
        proof_key_applicable=proof_key_applicable,
        checker_acceptance=enabled,
    )


def _feature_observation(
    feature: CertificateFeatureClass,
    rule: CertificateTransitionRule,
    payload: MovePayload,
) -> TransitionObservation:
    proof_key_applicable = rule.required_proof_key is None or any(
        key_id == rule.required_proof_key and accepted and payload.proof_port == key_id
        for key_id, _, accepted in feature.proof_keys
    )
    enabled = feature_rule_applicable(feature, rule, payload)
    return TransitionObservation(
        owner=rule.edge_key.owner,
        enabled=enabled,
        public_observation=rule.edge_key.public_observation if enabled else None,
        dispatch_target=rule.dispatch_target if enabled else None,
        constructor_branch=rule.constructor_branch if enabled else None,
        proof_key_applicable=proof_key_applicable,
        checker_acceptance=enabled,
    )


def check_feature_adequacy(
    certificates: tuple[ConcreteCertificate, ...],
    rules: tuple[CertificateTransitionRule, ...],
    payloads: tuple[MovePayload, ...],
    program: CertificateFeatureProgram = DEFAULT_FEATURE_PROGRAM,
) -> tuple[AdequacyMismatch, ...]:
    """Check F(beta) o xi_concrete = xi_feature o beta on a finite set."""

    mismatches = []
    for certificate in certificates:
        feature = extract_certificate_features(certificate, program)
        for rule in rules:
            for payload in payloads:
                concrete_view = _concrete_observation(certificate, rule, payload)
                feature_view = _feature_observation(feature, rule, payload)
                dimensions = (
                    "owner",
                    "enabled",
                    "public_observation",
                    "dispatch_target",
                    "constructor_branch",
                    "proof_key_applicable",
                    "checker_acceptance",
                )
                mismatches.extend(
                    AdequacyMismatch(certificate.certificate_id, rule.rule_id, dimension)
                    for dimension in dimensions
                    if getattr(concrete_view, dimension) != getattr(feature_view, dimension)
                )
                if concrete_view.enabled != feature_view.enabled:
                    continue
                if not concrete_view.enabled:
                    continue
                concrete_target = extract_certificate_features(
                    apply_concrete_rule(certificate, rule, payload), program
                )
                feature_target = apply_feature_rule(feature, rule, payload)
                if concrete_target != feature_target:
                    mismatches.append(
                        AdequacyMismatch(
                            certificate.certificate_id, rule.rule_id, "successor_feature_class"
                        )
                    )
    return tuple(mismatches)


__all__ = [
    "AdequacyMismatch",
    "CertificateTransitionRule",
    "TransitionObservation",
    "apply_concrete_rule",
    "apply_feature_rule",
    "check_feature_adequacy",
    "concrete_rule_applicable",
    "feature_rule_applicable",
]
