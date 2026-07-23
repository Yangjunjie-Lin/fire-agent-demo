"""One-way deterministic certificate revocation."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Sequence

from ..contracts import AssuranceCertificate
from ..contracts.common import utc_iso


class CertificateRevocationService:
    authority = "deterministic_a_cham_invalidation_engine"

    def revoke(
        self,
        *,
        certificate: AssuranceCertificate,
        event_id: str,
        reason_codes: Sequence[str],
        revoked_at: Any,
        propagation_run_id: str,
    ) -> AssuranceCertificate:
        if certificate.issued_by.lower() in {"agent_brain", "llm", "model"}:
            raise ValueError("Agent Brain cannot participate in certificate revocation")
        if certificate.revoked_at is not None:
            return certificate
        timestamp = utc_iso(revoked_at)
        reasons = tuple(sorted(set(str(item) for item in reason_codes if str(item))))
        if not reasons:
            raise ValueError("certificate revocation requires a reason")
        return replace(
            certificate,
            verification_status="REVOKED",
            release_eligibility="WITHHELD",
            revoked_at=timestamp,
            revocation_reason=(
                f"event={event_id};run={propagation_run_id};reasons="
                + ",".join(reasons)
            ),
            updated_at=timestamp,
        )


__all__ = ["CertificateRevocationService"]
