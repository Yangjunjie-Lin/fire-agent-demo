"""Immutable certificate lifecycle adapter over the canonical certificate model."""

from __future__ import annotations

from typing import Any, Sequence

from ..contracts import AssuranceCertificate
from ..contracts.common import parse_utc_iso, stable_record_hash, utc_iso
from ..invalidation import CertificateRevocationService
from .contracts import CertificateLifecycleStatus


def _rehash(payload: dict[str, Any]) -> str:
    return stable_record_hash(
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


def certificate_lifecycle_status(
    certificate: AssuranceCertificate,
    *,
    at_time: Any,
) -> CertificateLifecycleStatus:
    if certificate.revoked_at is not None or certificate.verification_status == "REVOKED":
        return CertificateLifecycleStatus.REVOKED
    if certificate.provenance.get("superseded_by_certificate_id"):
        return CertificateLifecycleStatus.SUPERSEDED
    if certificate.valid_until is not None and parse_utc_iso(utc_iso(at_time)) >= parse_utc_iso(certificate.valid_until):
        return CertificateLifecycleStatus.EXPIRED
    failures = " ".join(certificate.failure_reasons).casefold()
    if "hitl" in failures or "human" in failures:
        return CertificateLifecycleStatus.HITL_PENDING
    if certificate.verification_status != "VERIFIED":
        return CertificateLifecycleStatus.REVERIFICATION_REQUIRED
    return CertificateLifecycleStatus.ACTIVE


class CertificateAuthorityService:
    """Apply dispositions; never invent authority verdicts or reactivate IDs."""

    def apply_invalidation(
        self,
        *,
        certificates: Sequence[AssuranceCertificate],
        dispositions: dict[str, str],
        event_id: str,
        propagation_run_id: str,
        at_time: Any,
    ) -> tuple[AssuranceCertificate, ...]:
        updated: list[AssuranceCertificate] = []
        timestamp = utc_iso(at_time)
        for certificate in certificates:
            disposition = dispositions.get(certificate.certificate_id, "PRESERVE")
            if disposition == "REVOKE":
                updated.append(
                    CertificateRevocationService().revoke(
                        certificate=certificate,
                        event_id=event_id,
                        reason_codes=("CRITICAL_DEPENDENCY_INVALIDATED",),
                        revoked_at=timestamp,
                        propagation_run_id=propagation_run_id,
                    )
                )
                continue
            if disposition in {"RECHECK_REQUIRED", "INCOMPLETE"} and certificate.revoked_at is None:
                provenance = {
                    **certificate.provenance,
                    "reverification_required_by_event_id": event_id,
                    "reverification_required_by_run_id": propagation_run_id,
                }
                payload = {
                    **certificate.to_dict(),
                    "verification_status": "INCOMPLETE",
                    "release_eligibility": "WITHHELD",
                    "updated_at": timestamp,
                    "provenance": provenance,
                    "certificate_hash": "",
                }
                payload["certificate_hash"] = _rehash(payload)
                updated.append(AssuranceCertificate(**payload))
                continue
            updated.append(certificate)
        return tuple(updated)

    @staticmethod
    def assert_lineage(
        *,
        old_certificates: Sequence[AssuranceCertificate],
        new_certificates: Sequence[AssuranceCertificate],
    ) -> None:
        old_by_id = {item.certificate_id: item for item in old_certificates}
        new_ids = {item.certificate_id for item in new_certificates}
        if set(old_by_id) & new_ids:
            raise ValueError("new certificate reused an existing certificate ID")
        revoked = {
            item.certificate_id
            for item in old_certificates
            if item.revoked_at is not None or item.verification_status == "REVOKED"
        }
        for certificate in new_certificates:
            parent = certificate.provenance.get("derived_from_certificate_id") or certificate.provenance.get("supersedes_certificate_id")
            if parent is not None and str(parent) not in old_by_id:
                raise ValueError("certificate lineage references an unknown parent")
            if certificate.certificate_id in revoked:
                raise ValueError("revoked certificate identity cannot be reactivated")


__all__ = ["CertificateAuthorityService", "certificate_lifecycle_status"]
