"""Typed dependency, certificate-link, and verification-cache contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .common import (
    ContractValidationError,
    StrictContractMixin,
    canonical_json,
    require_dict,
    require_enum,
    require_optional_text,
    require_probability,
    require_text,
    require_utc,
    stable_hash,
    validate_common,
)


DEPENDENCY_SCHEMA_VERSION = "a-cham-plan-dependency-v1"
CERTIFICATE_DEPENDENCY_SCHEMA_VERSION = "a-cham-certificate-dependency-v1"
VERIFICATION_CACHE_SCHEMA_VERSION = "a-cham-verification-cache-v1"
VERIFICATION_CACHE_SCHEMA_VERSION_V2 = "a-cham-verification-cache-v2"

DEPENDENCY_TYPES = frozenset(
    {
        "RULE",
        "EVIDENCE",
        "STATE",
        "PRECONDITION",
        "CONFIRMATION",
        "RESOURCE",
        "AUTHORITY",
        "RELEASE_OBLIGATION",
    }
)
RELATION_TYPES = frozenset(
    {
        "SUPPORTS",
        "REQUIRES",
        "SATISFIES",
        "ENABLES",
        "CONTRADICTS",
        "BLOCKS",
        "CONFIRMS",
        "INVALIDATES",
        "DEPENDS_ON",
    }
)
LOGICAL_OPERATORS = frozenset({"AND", "OR", "NOT", "THRESHOLD", "NONE"})
DEPENDENCY_STATUSES = frozenset({"VALID", "INVALID", "UNKNOWN", "CONFLICTED"})
PROPAGATION_POLICIES = frozenset(
    {
        "RECHECK_DEPENDENCY",
        "INVALIDATE_ACTION",
        "RECHECK_ACTION",
        "INVALIDATE_PLAN_SUFFIX",
        "INVALIDATE_ENTIRE_PLAN",
        "REQUIRE_HITL",
        "IMMEDIATE_BLOCK",
    }
)
VALIDATION_STATUSES = frozenset({"VALIDATED", "INCOMPLETE", "INVALID"})
REVIEW_STATUSES = frozenset({"UNREVIEWED", "REVIEWED", "REJECTED"})
CACHE_STATUSES = frozenset(
    {
        "VALID",
        "INVALID",
        "EXPIRED",
        "INVALIDATED",
        "VERSION_MISMATCH",
        "CONTEXT_MISMATCH",
        "REVOKED_SOURCE",
        "UNKNOWN",
    }
)


def _string_list(value: Any, field: str) -> list[str]:
    if not isinstance(value, list):
        raise ContractValidationError(f"{field} must be a list")
    result = [require_text(item, f"{field}[]") for item in value]
    if len(result) != len(set(result)):
        raise ContractValidationError(f"{field} must contain unique values")
    return result


def _optional_utc(value: Any, field: str) -> None:
    if value is not None:
        require_utc(value, field)


@dataclass(frozen=True, slots=True)
class PlanDependency(StrictContractMixin):
    dependency_id: str
    plan_id: str
    plan_version_id: str
    plan_step_id: str
    action_id: str
    dependency_type: str
    dependency_source_id: str
    relation_type: str
    logical_group_id: str | None
    logical_operator: str
    is_hard: bool
    criticality: str
    confidence: float
    authority_level: str
    valid_from: str | None
    valid_until: str | None
    source_version: str | None
    snapshot_id: str | None
    invalidating_event_types: list[str]
    propagation_policy: str
    extraction_method: str
    validation_status: str
    review_status: str
    current_status: str
    invalidation_reason: str | None
    schema_version: str
    created_at: str
    updated_at: str
    source: str
    provenance: dict[str, Any]
    metadata: dict[str, Any]

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        payload = self.to_dict()
        validate_common(payload, name="PlanDependency")
        for field in (
            "dependency_id",
            "plan_id",
            "plan_version_id",
            "plan_step_id",
            "action_id",
            "dependency_source_id",
            "criticality",
            "authority_level",
            "extraction_method",
        ):
            require_text(payload[field], f"PlanDependency.{field}")
        require_enum(
            payload["dependency_type"],
            "PlanDependency.dependency_type",
            DEPENDENCY_TYPES,
        )
        require_enum(
            payload["relation_type"], "PlanDependency.relation_type", RELATION_TYPES
        )
        require_enum(
            payload["logical_operator"],
            "PlanDependency.logical_operator",
            LOGICAL_OPERATORS,
        )
        require_probability(payload["confidence"], "PlanDependency.confidence")
        for field in (
            "logical_group_id",
            "source_version",
            "snapshot_id",
            "invalidation_reason",
        ):
            require_optional_text(payload[field], f"PlanDependency.{field}")
        _optional_utc(payload["valid_from"], "PlanDependency.valid_from")
        _optional_utc(payload["valid_until"], "PlanDependency.valid_until")
        _string_list(
            payload["invalidating_event_types"],
            "PlanDependency.invalidating_event_types",
        )
        require_enum(
            payload["propagation_policy"],
            "PlanDependency.propagation_policy",
            PROPAGATION_POLICIES,
        )
        require_enum(
            payload["validation_status"],
            "PlanDependency.validation_status",
            VALIDATION_STATUSES,
        )
        require_enum(
            payload["review_status"], "PlanDependency.review_status", REVIEW_STATUSES
        )
        require_enum(
            payload["current_status"],
            "PlanDependency.current_status",
            DEPENDENCY_STATUSES,
        )
        if payload["schema_version"] != DEPENDENCY_SCHEMA_VERSION:
            raise ContractValidationError("unsupported PlanDependency.schema_version")

    def dependency_hash(self) -> str:
        return stable_hash(
            {
                key: value
                for key, value in self.to_dict().items()
                if key
                not in {
                    "created_at",
                    "updated_at",
                    "metadata",
                    "invalidation_reason",
                    "current_status",
                }
            }
        )


@dataclass(frozen=True, slots=True)
class CertificateDependency(StrictContractMixin):
    certificate_dependency_id: str
    certificate_id: str
    dependency_id: str
    dependency_hash: str
    dependency_status_at_issue: str
    source_version_at_issue: str | None
    snapshot_id_at_issue: str | None
    is_critical: bool
    schema_version: str
    created_at: str
    updated_at: str
    source: str
    provenance: dict[str, Any]
    metadata: dict[str, Any]

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        payload = self.to_dict()
        validate_common(payload, name="CertificateDependency")
        for field in (
            "certificate_dependency_id",
            "certificate_id",
            "dependency_id",
            "dependency_hash",
        ):
            require_text(payload[field], f"CertificateDependency.{field}")
        require_enum(
            payload["dependency_status_at_issue"],
            "CertificateDependency.dependency_status_at_issue",
            DEPENDENCY_STATUSES,
        )
        for field in ("source_version_at_issue", "snapshot_id_at_issue"):
            require_optional_text(payload[field], f"CertificateDependency.{field}")
        if payload["schema_version"] != CERTIFICATE_DEPENDENCY_SCHEMA_VERSION:
            raise ContractValidationError(
                "unsupported CertificateDependency.schema_version"
            )


@dataclass(frozen=True, slots=True)
class VerificationCacheEntry(StrictContractMixin):
    cache_entry_id: str
    certificate_id: str
    plan_version_id: str
    action_id: str | None
    dependency_hash: str
    verifier_name: str
    verifier_version: str
    policy_bundle_version: str
    resource_bundle_hash: str
    verification_result: dict[str, Any]
    valid_until: str | None
    cache_status: str
    schema_version: str
    created_at: str
    updated_at: str
    source: str
    provenance: dict[str, Any]
    metadata: dict[str, Any]
    verification_target_type: str | None = None
    semantic_fingerprint: str | None = None
    dependency_closure_hash: str | None = None
    snapshot_compatibility_hash: str | None = None
    action_catalog_version: str | None = None
    confirmation_context_hash: str | None = None
    plan_ordering_context_hash: str | None = None
    semantic_cache_key: str | None = None
    cache_entry_version: str | None = None
    source_certificate_hash: str | None = None
    invalidation_reason: str | None = None
    invalidated_at: str | None = None

    def __post_init__(self) -> None:
        self.validate()

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "VerificationCacheEntry":
        data = dict(payload)
        for field in (
            "verification_target_type",
            "semantic_fingerprint",
            "dependency_closure_hash",
            "snapshot_compatibility_hash",
            "action_catalog_version",
            "confirmation_context_hash",
            "plan_ordering_context_hash",
            "semantic_cache_key",
            "cache_entry_version",
            "source_certificate_hash",
            "invalidation_reason",
            "invalidated_at",
        ):
            data.setdefault(field, None)
        return cls(**data)

    def validate(self) -> None:
        payload = self.to_dict()
        validate_common(payload, name="VerificationCacheEntry")
        for field in (
            "cache_entry_id",
            "certificate_id",
            "plan_version_id",
            "dependency_hash",
            "verifier_name",
            "verifier_version",
            "policy_bundle_version",
            "resource_bundle_hash",
        ):
            require_text(payload[field], f"VerificationCacheEntry.{field}")
        require_optional_text(payload["action_id"], "VerificationCacheEntry.action_id")
        canonical_json(
            require_dict(
                payload["verification_result"],
                "VerificationCacheEntry.verification_result",
            )
        )
        _optional_utc(payload["valid_until"], "VerificationCacheEntry.valid_until")
        require_enum(
            payload["cache_status"],
            "VerificationCacheEntry.cache_status",
            CACHE_STATUSES,
        )
        if payload["schema_version"] not in {
            VERIFICATION_CACHE_SCHEMA_VERSION,
            VERIFICATION_CACHE_SCHEMA_VERSION_V2,
        }:
            raise ContractValidationError(
                "unsupported VerificationCacheEntry.schema_version"
            )
        v2_fields = (
            "verification_target_type",
            "semantic_fingerprint",
            "dependency_closure_hash",
            "snapshot_compatibility_hash",
            "action_catalog_version",
            "confirmation_context_hash",
            "plan_ordering_context_hash",
            "semantic_cache_key",
            "cache_entry_version",
            "source_certificate_hash",
        )
        if payload["schema_version"] == VERIFICATION_CACHE_SCHEMA_VERSION_V2:
            for field in v2_fields:
                require_text(payload[field], f"VerificationCacheEntry.{field}")
        else:
            for field in v2_fields:
                require_optional_text(payload[field], f"VerificationCacheEntry.{field}")
        require_optional_text(
            payload["invalidation_reason"],
            "VerificationCacheEntry.invalidation_reason",
        )
        _optional_utc(
            payload["invalidated_at"], "VerificationCacheEntry.invalidated_at"
        )
        if payload["cache_status"] == "INVALIDATED" and not (
            payload["invalidation_reason"] and payload["invalidated_at"]
        ):
            raise ContractValidationError(
                "invalidated cache entry requires reason and timestamp"
            )

    def cache_key(self) -> str:
        if self.schema_version == VERIFICATION_CACHE_SCHEMA_VERSION_V2:
            assert self.semantic_cache_key is not None
            return self.semantic_cache_key
        return stable_hash(
            {
                "certificate_id": self.certificate_id,
                "plan_version_id": self.plan_version_id,
                "action_id": self.action_id,
                "dependency_hash": self.dependency_hash,
                "verifier_name": self.verifier_name,
                "verifier_version": self.verifier_version,
                "policy_bundle_version": self.policy_bundle_version,
                "resource_bundle_hash": self.resource_bundle_hash,
            }
        )


__all__ = [
    "CACHE_STATUSES",
    "CERTIFICATE_DEPENDENCY_SCHEMA_VERSION",
    "DEPENDENCY_SCHEMA_VERSION",
    "DEPENDENCY_STATUSES",
    "DEPENDENCY_TYPES",
    "LOGICAL_OPERATORS",
    "PROPAGATION_POLICIES",
    "RELATION_TYPES",
    "REVIEW_STATUSES",
    "VALIDATION_STATUSES",
    "VERIFICATION_CACHE_SCHEMA_VERSION",
    "VERIFICATION_CACHE_SCHEMA_VERSION_V2",
    "CertificateDependency",
    "PlanDependency",
    "VerificationCacheEntry",
]
