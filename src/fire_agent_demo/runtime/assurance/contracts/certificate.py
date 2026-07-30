"""Deterministic assurance-certificate contract for persisted verification."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .common import (
    ContractValidationError,
    StrictContractMixin,
    canonical_json,
    require_dict,
    require_enum,
    require_list,
    require_optional_text,
    require_text,
    require_utc,
    stable_record_hash,
    validate_common,
)


ASSURANCE_CERTIFICATE_SCHEMA_VERSION = "a-cham-assurance-certificate-v1"
CERTIFICATE_TYPES = frozenset({"PLAN", "ACTION"})
CERTIFICATE_VERIFICATION_STATUSES = frozenset(
    {"INCOMPLETE", "VERIFIED", "INVALID", "REVOKED"}
)
RELEASE_ELIGIBILITY_STATUSES = frozenset(
    {"UNKNOWN", "NOT_ELIGIBLE", "ELIGIBLE", "WITHHELD"}
)


def _string_list(value: Any, field: str) -> list[str]:
    values = require_list(value, field)
    result = [require_text(item, f"{field}[]") for item in values]
    if len(result) != len(set(result)):
        raise ContractValidationError(f"{field} must contain unique IDs")
    return result


@dataclass(frozen=True, slots=True)
class AssuranceCertificate(StrictContractMixin):
    certificate_id: str
    certificate_type: str
    plan_id: str
    plan_version_id: str
    action_id: str | None
    plan_step_id: str | None
    verification_status: str
    release_eligibility: str
    issued_by: str
    verifier_name: str
    verifier_version: str
    policy_bundle_version: str
    resource_bundle_hash: str
    snapshot_id: str | None
    dependency_hash: str
    proof_payload: dict[str, Any]
    failure_reasons: list[str]
    valid_from: str
    valid_until: str | None
    revoked_at: str | None
    revocation_reason: str | None
    certificate_hash: str
    real_world_execution_allowed: bool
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
        validate_common(payload, name="AssuranceCertificate")
        for field in (
            "certificate_id",
            "plan_id",
            "plan_version_id",
            "issued_by",
            "verifier_name",
            "verifier_version",
            "policy_bundle_version",
            "resource_bundle_hash",
            "dependency_hash",
            "certificate_hash",
        ):
            require_text(payload[field], f"AssuranceCertificate.{field}")
        require_enum(
            payload["certificate_type"],
            "AssuranceCertificate.certificate_type",
            CERTIFICATE_TYPES,
        )
        require_enum(
            payload["verification_status"],
            "AssuranceCertificate.verification_status",
            CERTIFICATE_VERIFICATION_STATUSES,
        )
        require_enum(
            payload["release_eligibility"],
            "AssuranceCertificate.release_eligibility",
            RELEASE_ELIGIBILITY_STATUSES,
        )
        if payload["issued_by"].lower() in {
            "agent_brain",
            "llm",
            "model",
            "free_decision_llm",
        }:
            raise ContractValidationError(
                "Agent Brain cannot issue AssuranceCertificate"
            )
        for field in (
            "action_id",
            "plan_step_id",
            "snapshot_id",
            "valid_until",
            "revoked_at",
            "revocation_reason",
        ):
            require_optional_text(payload[field], f"AssuranceCertificate.{field}")
        canonical_json(
            require_dict(payload["proof_payload"], "AssuranceCertificate.proof_payload")
        )
        _string_list(payload["failure_reasons"], "AssuranceCertificate.failure_reasons")
        require_utc(payload["valid_from"], "AssuranceCertificate.valid_from")
        for field in ("valid_until", "revoked_at"):
            if payload[field] is not None:
                require_utc(payload[field], f"AssuranceCertificate.{field}")
        if payload["revoked_at"] is not None:
            if (
                payload["verification_status"] != "REVOKED"
                or not payload["revocation_reason"]
            ):
                raise ContractValidationError(
                    "revoked certificate must carry REVOKED status and reason"
                )
        if (
            payload["verification_status"] == "REVOKED"
            and payload["revoked_at"] is None
        ):
            raise ContractValidationError("REVOKED certificate must carry revoked_at")
        if (
            payload["release_eligibility"] == "ELIGIBLE"
            and payload["verification_status"] != "VERIFIED"
        ):
            raise ContractValidationError(
                "only VERIFIED certificates can be release eligible"
            )
        if payload["real_world_execution_allowed"] is not False:
            raise ContractValidationError(
                "AssuranceCertificate.real_world_execution_allowed must be false"
            )
        expected = stable_record_hash(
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
        if payload["certificate_hash"] != expected:
            raise ContractValidationError(
                "AssuranceCertificate.certificate_hash does not match content"
            )
        if payload["schema_version"] != ASSURANCE_CERTIFICATE_SCHEMA_VERSION:
            raise ContractValidationError(
                "unsupported AssuranceCertificate.schema_version"
            )


__all__ = [
    "ASSURANCE_CERTIFICATE_SCHEMA_VERSION",
    "CERTIFICATE_TYPES",
    "CERTIFICATE_VERIFICATION_STATUSES",
    "RELEASE_ELIGIBILITY_STATUSES",
    "AssuranceCertificate",
]
