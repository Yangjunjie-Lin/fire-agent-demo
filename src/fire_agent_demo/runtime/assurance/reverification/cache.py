"""Versioned semantic validation over the existing VerificationCacheEntry store."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable

from ..contracts import AssuranceCertificate, VerificationCacheEntry
from ..contracts.common import parse_utc_iso, stable_hash, utc_iso
from ..contracts.dependency import VERIFICATION_CACHE_SCHEMA_VERSION_V2
from .contracts import (
    AssuranceBundle,
    CacheLookupResult,
    CertificateReuseDecision,
    VerificationCacheKey,
)
from .enums import CacheEntryState, ReuseDecision
from .fingerprints import (
    action_dependency_closure_fingerprint,
    action_instance_fingerprint,
    ordering_context_fingerprint,
)


CACHE_ENTRY_VERSION = "2.0.0"
_ALLOWED_RESULT_VERDICTS = frozenset(
    {"VERIFIED", "VALID", "PASSED", "approved", "human_confirmed"}
)


def build_verification_cache_key(
    bundle: AssuranceBundle,
    *,
    action_id: str,
    verifier_name: str,
    verifier_version: str,
) -> VerificationCacheKey:
    closure_hash = action_dependency_closure_fingerprint(bundle, action_id)
    semantic_fingerprint = action_instance_fingerprint(
        bundle.plan_version,
        action_id,
        bundle.dependencies,
        action_catalog_version=bundle.action_catalog_version,
    )
    core = {
        "verification_target_type": "ACTION",
        "semantic_fingerprint": semantic_fingerprint,
        "dependency_closure_hash": closure_hash,
        "snapshot_compatibility_hash": stable_hash(
            bundle.snapshot_compatibility
            or {"snapshot_id": bundle.snapshot_id, "compatible": True}
        ),
        "verifier_name": verifier_name,
        "verifier_version": verifier_version,
        "policy_bundle_version": bundle.policy_bundle_version,
        "resource_bundle_hash": bundle.resource_bundle_hash,
        "action_catalog_version": bundle.action_catalog_version,
        "confirmation_context_hash": stable_hash(bundle.confirmation_context),
        "plan_ordering_context_hash": ordering_context_fingerprint(
            bundle.plan_version, action_id
        ),
        "schema_version": "a-cham-semantic-cache-key-v1",
    }
    payload = {**core, "cache_key_hash": ""}
    payload["cache_key_hash"] = stable_hash(
        {key: value for key, value in payload.items() if key != "cache_key_hash"}
    )
    return VerificationCacheKey(**payload)


def make_cache_entry(
    *,
    key: VerificationCacheKey,
    source_certificate: AssuranceCertificate,
    verification_result: dict[str, Any],
    valid_until: str | None,
    created_at: str,
) -> VerificationCacheEntry:
    verdict = str(
        verification_result.get("verdict")
        or verification_result.get("status")
        or "UNKNOWN"
    )
    if verdict not in _ALLOWED_RESULT_VERDICTS:
        raise ValueError("only complete deterministic verification may enter cache")
    if (
        source_certificate.verification_status != "VERIFIED"
        or source_certificate.revoked_at
    ):
        raise ValueError("cache source certificate must be currently VERIFIED")
    timestamp = utc_iso(created_at)
    entry_id = f"VCACHE_{key.cache_key_hash[:24].upper()}"
    return VerificationCacheEntry(
        cache_entry_id=entry_id,
        certificate_id=source_certificate.certificate_id,
        plan_version_id=source_certificate.plan_version_id,
        action_id=source_certificate.action_id,
        dependency_hash=source_certificate.dependency_hash,
        verifier_name=key.verifier_name,
        verifier_version=key.verifier_version,
        policy_bundle_version=key.policy_bundle_version,
        resource_bundle_hash=key.resource_bundle_hash,
        verification_result=dict(verification_result),
        valid_until=valid_until,
        cache_status=CacheEntryState.VALID.value,
        schema_version=VERIFICATION_CACHE_SCHEMA_VERSION_V2,
        created_at=timestamp,
        updated_at=timestamp,
        source="selective_reverification_cache",
        provenance={
            "source_plan_version_id": source_certificate.plan_version_id,
            "source_certificate_id": source_certificate.certificate_id,
            "cache_key_schema_version": key.schema_version,
        },
        metadata={},
        verification_target_type=key.verification_target_type,
        semantic_fingerprint=key.semantic_fingerprint,
        dependency_closure_hash=key.dependency_closure_hash,
        snapshot_compatibility_hash=key.snapshot_compatibility_hash,
        action_catalog_version=key.action_catalog_version,
        confirmation_context_hash=key.confirmation_context_hash,
        plan_ordering_context_hash=key.plan_ordering_context_hash,
        semantic_cache_key=key.cache_key_hash,
        cache_entry_version=CACHE_ENTRY_VERSION,
        source_certificate_hash=source_certificate.certificate_hash,
        invalidation_reason=None,
        invalidated_at=None,
    )


class VerificationCache:
    """Cache candidate source; authority remains in the reuse policy and verifiers."""

    def __init__(
        self,
        repository: Any | None = None,
        *,
        clock: Callable[[], Any] = lambda: "1970-01-01T00:00:00+00:00",
    ) -> None:
        self.repository = repository
        self.clock = clock
        self._entries: dict[str, VerificationCacheEntry] = {}

    def put(self, entry: VerificationCacheEntry) -> VerificationCacheEntry:
        if entry.schema_version != VERIFICATION_CACHE_SCHEMA_VERSION_V2:
            raise ValueError("selective re-verification writes cache v2 only")
        assert entry.semantic_cache_key is not None
        existing = self.get(entry.semantic_cache_key)
        if existing is not None:
            if existing.to_dict() != entry.to_dict():
                raise ValueError("semantic cache key collision")
            return existing
        if self.repository is not None:
            self.repository.create(entry)
        self._entries[entry.semantic_cache_key] = entry
        return entry

    def get(self, semantic_cache_key: str) -> VerificationCacheEntry | None:
        if semantic_cache_key in self._entries:
            return self._entries[semantic_cache_key]
        if self.repository is not None:
            entry = self.repository.get_by_semantic_key(semantic_cache_key)
            if entry is not None:
                self._entries[semantic_cache_key] = entry
            return entry
        return None

    def lookup(
        self,
        *,
        key: VerificationCacheKey,
        source_certificate: AssuranceCertificate | None,
        reuse_decision: CertificateReuseDecision | None,
    ) -> tuple[CacheLookupResult, VerificationCacheEntry | None]:
        entry = self.get(key.cache_key_hash)
        if entry is None:
            return (
                CacheLookupResult(
                    cache_key_hash=key.cache_key_hash,
                    cache_entry_id=None,
                    raw_cache_hit=False,
                    accepted_cache_hit=False,
                    rejected_cache_hit=False,
                    cache_miss=True,
                    state=CacheEntryState.UNKNOWN.value,
                    rejection_reason=None,
                ),
                None,
            )
        state = CacheEntryState.VALID
        reason: str | None = None
        now = utc_iso(self.clock())
        if entry.cache_status != CacheEntryState.VALID.value:
            try:
                state = CacheEntryState(entry.cache_status)
            except ValueError:
                state = CacheEntryState.UNKNOWN
            reason = f"CACHE_STATUS_{entry.cache_status}"
        elif entry.valid_until and parse_utc_iso(now) >= parse_utc_iso(
            entry.valid_until
        ):
            state = CacheEntryState.EXPIRED
            reason = "CACHE_ENTRY_EXPIRED"
        elif source_certificate is None:
            state = CacheEntryState.REVOKED_SOURCE
            reason = "CACHE_SOURCE_CERTIFICATE_MISSING"
        elif (
            source_certificate.verification_status == "REVOKED"
            or source_certificate.revoked_at
        ):
            state = CacheEntryState.REVOKED_SOURCE
            reason = "CACHE_SOURCE_CERTIFICATE_REVOKED"
        elif entry.source_certificate_hash != source_certificate.certificate_hash:
            state = CacheEntryState.CONTEXT_MISMATCH
            reason = "CACHE_SOURCE_CERTIFICATE_HASH_MISMATCH"
        elif entry.cache_entry_version != CACHE_ENTRY_VERSION:
            state = CacheEntryState.VERSION_MISMATCH
            reason = "CACHE_ENTRY_VERSION_MISMATCH"
        elif any(
            (
                entry.semantic_fingerprint != key.semantic_fingerprint,
                entry.dependency_closure_hash != key.dependency_closure_hash,
                entry.snapshot_compatibility_hash != key.snapshot_compatibility_hash,
                entry.confirmation_context_hash != key.confirmation_context_hash,
                entry.plan_ordering_context_hash != key.plan_ordering_context_hash,
            )
        ):
            state = CacheEntryState.CONTEXT_MISMATCH
            reason = "CACHE_SEMANTIC_CONTEXT_MISMATCH"
        elif any(
            (
                entry.verifier_name != key.verifier_name,
                entry.verifier_version != key.verifier_version,
                entry.policy_bundle_version != key.policy_bundle_version,
                entry.resource_bundle_hash != key.resource_bundle_hash,
                entry.action_catalog_version != key.action_catalog_version,
            )
        ):
            state = CacheEntryState.VERSION_MISMATCH
            reason = "CACHE_AUTHORITY_VERSION_MISMATCH"
        elif (
            reuse_decision is None
            or reuse_decision.decision is not ReuseDecision.REUSE_ALLOWED
        ):
            state = CacheEntryState.CONTEXT_MISMATCH
            reason = "CACHE_REUSE_POLICY_REJECTED"
        accepted = state is CacheEntryState.VALID and reason is None
        return (
            CacheLookupResult(
                cache_key_hash=key.cache_key_hash,
                cache_entry_id=entry.cache_entry_id,
                raw_cache_hit=True,
                accepted_cache_hit=accepted,
                rejected_cache_hit=not accepted,
                cache_miss=False,
                state=state.value,
                rejection_reason=reason,
            ),
            entry if accepted else None,
        )

    def invalidate(self, semantic_cache_key: str, *, reason: str) -> bool:
        entry = self.get(semantic_cache_key)
        if entry is None:
            return False
        timestamp = utc_iso(self.clock())
        invalidated = replace(
            entry,
            cache_status=CacheEntryState.INVALIDATED.value,
            invalidation_reason=reason,
            invalidated_at=timestamp,
            updated_at=timestamp,
        )
        if self.repository is not None:
            self.repository.invalidate(
                entry.cache_entry_id, reason=reason, invalidated_at=timestamp
            )
        self._entries[semantic_cache_key] = invalidated
        return True


__all__ = [
    "CACHE_ENTRY_VERSION",
    "VerificationCache",
    "build_verification_cache_key",
    "make_cache_entry",
]
