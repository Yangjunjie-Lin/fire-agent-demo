"""Strict ACTAH node and provenance contracts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping

from ..contracts.common import (
    canonical_json,
    parse_utc_iso,
    require_dict,
    require_optional_text,
    require_probability,
    require_text,
    stable_hash,
)
from .enums import ACTAHNodeType, AssuranceStatus, AuthorityLevel
from .errors import ACTAHContractError


NODE_SCHEMA_VERSION = "a-cham-actah-node-v1"
PROVENANCE_SCHEMA_VERSION = "a-cham-actah-provenance-v1"
PAYLOAD_SCHEMA_VERSION = "a-cham-actah-payload-v1"
_ID_RE = re.compile(r"^[A-Z][A-Z0-9_.:-]{2,127}$")


@dataclass(frozen=True, slots=True)
class ACTAHProvenance:
    source_contract_type: str
    source_record_id: str
    source_file_or_repository: str
    source_hash: str
    compiler_name: str
    compiler_version: str
    compiled_at: str
    trace_id: str | None
    run_id: str | None
    related_record_ids: tuple[str, ...] = ()
    schema_version: str = PROVENANCE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for name in (
            "source_contract_type",
            "source_record_id",
            "source_file_or_repository",
            "source_hash",
            "compiler_name",
            "compiler_version",
            "compiled_at",
        ):
            require_text(getattr(self, name), f"provenance.{name}")
        parse_utc_iso(self.compiled_at)
        for name in ("trace_id", "run_id"):
            require_optional_text(getattr(self, name), f"provenance.{name}")
        if self.schema_version != PROVENANCE_SCHEMA_VERSION:
            raise ACTAHContractError("unsupported provenance schema")
        if len(self.related_record_ids) != len(set(self.related_record_ids)):
            raise ACTAHContractError("provenance related records must be unique")
        for item in self.related_record_ids:
            require_text(item, "provenance.related_record_ids[]")

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_contract_type": self.source_contract_type,
            "source_record_id": self.source_record_id,
            "source_file_or_repository": self.source_file_or_repository,
            "source_hash": self.source_hash,
            "compiler_name": self.compiler_name,
            "compiler_version": self.compiler_version,
            "compiled_at": self.compiled_at,
            "trace_id": self.trace_id,
            "run_id": self.run_id,
            "related_record_ids": list(self.related_record_ids),
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ACTAHProvenance":
        expected = {
            "source_contract_type",
            "source_record_id",
            "source_file_or_repository",
            "source_hash",
            "compiler_name",
            "compiler_version",
            "compiled_at",
            "trace_id",
            "run_id",
            "related_record_ids",
            "schema_version",
        }
        unknown = set(payload) - expected
        if unknown:
            raise ACTAHContractError(f"unknown provenance fields: {sorted(unknown)}")
        return cls(
            source_contract_type=str(payload["source_contract_type"]),
            source_record_id=str(payload["source_record_id"]),
            source_file_or_repository=str(payload["source_file_or_repository"]),
            source_hash=str(payload["source_hash"]),
            compiler_name=str(payload["compiler_name"]),
            compiler_version=str(payload["compiler_version"]),
            compiled_at=str(payload["compiled_at"]),
            trace_id=payload["trace_id"],
            run_id=payload["run_id"],
            related_record_ids=tuple(
                str(item) for item in payload.get("related_record_ids", [])
            ),
            schema_version=str(
                payload.get("schema_version", PROVENANCE_SCHEMA_VERSION)
            ),
        )

    def semantic_dict(self) -> dict[str, Any]:
        payload = self.to_dict()
        for key in ("source_file_or_repository", "compiled_at", "trace_id", "run_id"):
            payload.pop(key, None)
        return payload


def stable_node_id(
    node_type: ACTAHNodeType | str,
    canonical_source_id: str,
    plan_version_id: str | None,
    snapshot_id: str | None,
    source_version: str | None = None,
) -> str:
    node_type_value = getattr(node_type, "value", str(node_type))
    digest = stable_hash(
        {
            "node_type": node_type_value,
            "canonical_source_id": canonical_source_id,
            "plan_version_id": plan_version_id,
            "snapshot_id": snapshot_id,
            "source_version": source_version,
        }
    )[:24].upper()
    return f"ACTAH_NODE_{digest}"


def _validate_payload(payload: Mapping[str, Any], node_type: ACTAHNodeType) -> None:
    value = require_dict(dict(payload), "ACTAHNode.payload")
    schema = require_text(value.get("payload_schema_version"), "payload_schema_version")
    if schema != PAYLOAD_SCHEMA_VERSION:
        raise ACTAHContractError("unsupported ACTAH payload schema")
    kind = require_text(value.get("kind"), "payload.kind")
    if kind != node_type.value:
        raise ACTAHContractError("payload.kind must match node_type")
    canonical_json(value)


@dataclass(frozen=True, slots=True)
class ACTAHNode:
    node_id: str
    node_type: ACTAHNodeType
    canonical_source_id: str | None
    scene_id: str
    incident_id: str
    plan_id: str | None
    plan_version_id: str | None
    status: AssuranceStatus
    is_hard: bool
    criticality: float | str | None
    confidence: float | None
    authority_level: AuthorityLevel | None
    valid_from: str | None
    valid_until: str | None
    observed_at: str | None
    issued_at: str | None
    revoked_at: str | None
    source_version: str | None
    snapshot_id: str | None
    provenance: ACTAHProvenance
    payload: dict[str, Any]
    schema_version: str = NODE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if not isinstance(self.node_type, ACTAHNodeType):
            object.__setattr__(self, "node_type", ACTAHNodeType(self.node_type))
        if not isinstance(self.status, AssuranceStatus):
            object.__setattr__(self, "status", AssuranceStatus(self.status))
        if self.authority_level is not None and not isinstance(
            self.authority_level, AuthorityLevel
        ):
            object.__setattr__(
                self, "authority_level", AuthorityLevel(self.authority_level)
            )
        if not _ID_RE.fullmatch(self.node_id):
            raise ACTAHContractError("node_id must be a stable non-empty identifier")
        if self.canonical_source_id is not None:
            require_text(self.canonical_source_id, "canonical_source_id")
        require_text(self.scene_id, "scene_id")
        require_text(self.incident_id, "incident_id")
        for field in ("plan_id", "plan_version_id", "source_version", "snapshot_id"):
            require_optional_text(getattr(self, field), field)
        if self.confidence is not None:
            require_probability(self.confidence, "confidence")
        if isinstance(self.criticality, float) and self.criticality < 0:
            raise ACTAHContractError("criticality must be non-negative")
        for field in (
            "valid_from",
            "valid_until",
            "observed_at",
            "issued_at",
            "revoked_at",
        ):
            value = getattr(self, field)
            if value is not None:
                parse_utc_iso(value)
        if (
            self.valid_from
            and self.valid_until
            and parse_utc_iso(self.valid_until) < parse_utc_iso(self.valid_from)
        ):
            raise ACTAHContractError("valid_until cannot precede valid_from")
        if self.schema_version != NODE_SCHEMA_VERSION:
            raise ACTAHContractError("unsupported ACTAH node schema")
        if not isinstance(self.provenance, ACTAHProvenance):
            raise ACTAHContractError("node provenance must be ACTAHProvenance")
        _validate_payload(self.payload, self.node_type)
        if (
            self.node_type is ACTAHNodeType.ASSURANCE_CERTIFICATE
            and self.status is AssuranceStatus.VALID
        ):
            original = str(self.payload.get("verification_status") or "")
            if original in {"INVALID", "INCOMPLETE", "REVOKED"}:
                raise ACTAHContractError("invalid certificate cannot be a VALID node")

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "node_type": self.node_type.value,
            "canonical_source_id": self.canonical_source_id,
            "scene_id": self.scene_id,
            "incident_id": self.incident_id,
            "plan_id": self.plan_id,
            "plan_version_id": self.plan_version_id,
            "status": self.status.value,
            "is_hard": self.is_hard,
            "criticality": self.criticality,
            "confidence": self.confidence,
            "authority_level": self.authority_level.value
            if self.authority_level
            else None,
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
            "observed_at": self.observed_at,
            "issued_at": self.issued_at,
            "revoked_at": self.revoked_at,
            "source_version": self.source_version,
            "snapshot_id": self.snapshot_id,
            "provenance": self.provenance.to_dict(),
            "payload": self.payload,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ACTAHNode":
        expected = set(cls.__dataclass_fields__)
        unknown = set(payload) - expected
        if unknown and not all(str(item).startswith("x_") for item in unknown):
            raise ACTAHContractError(f"unknown ACTAH node fields: {sorted(unknown)}")
        return cls(
            node_id=str(payload["node_id"]),
            node_type=ACTAHNodeType(payload["node_type"]),
            canonical_source_id=payload["canonical_source_id"],
            scene_id=str(payload["scene_id"]),
            incident_id=str(payload["incident_id"]),
            plan_id=payload["plan_id"],
            plan_version_id=payload["plan_version_id"],
            status=AssuranceStatus(payload["status"]),
            is_hard=bool(payload["is_hard"]),
            criticality=payload["criticality"],
            confidence=payload["confidence"],
            authority_level=AuthorityLevel(payload["authority_level"])
            if payload["authority_level"]
            else None,
            valid_from=payload["valid_from"],
            valid_until=payload["valid_until"],
            observed_at=payload["observed_at"],
            issued_at=payload["issued_at"],
            revoked_at=payload["revoked_at"],
            source_version=payload["source_version"],
            snapshot_id=payload["snapshot_id"],
            provenance=ACTAHProvenance.from_dict(payload["provenance"]),
            payload=dict(payload["payload"]),
            schema_version=str(payload["schema_version"]),
        )


__all__ = [
    "ACTAHNode",
    "ACTAHProvenance",
    "NODE_SCHEMA_VERSION",
    "PAYLOAD_SCHEMA_VERSION",
    "PROVENANCE_SCHEMA_VERSION",
    "stable_node_id",
]
