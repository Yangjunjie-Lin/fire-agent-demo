"""Shared deterministic projection helpers for ACTAH adapters."""

from __future__ import annotations

from typing import Any, Mapping

from ...contracts.common import stable_hash
from ..enums import ACTAHNodeType, AssuranceStatus, AuthorityLevel
from ..node import (
    ACTAHNode,
    ACTAHProvenance,
    PAYLOAD_SCHEMA_VERSION,
    stable_node_id,
)
from ..semantics import authority_for_source


COMPILER_NAME = "actah_explicit_contract_builder"
COMPILER_VERSION = "a-cham-actah-builder-v1"


def payload_for(node_type: ACTAHNodeType, **values: Any) -> dict[str, Any]:
    return {
        "payload_schema_version": PAYLOAD_SCHEMA_VERSION,
        "kind": node_type.value,
        **values,
    }


def status_from_dependency(value: str) -> AssuranceStatus:
    return AssuranceStatus(value)


def provenance_from_record(
    record: Any,
    *,
    source_contract_type: str,
    source_record_id: str,
    source_file_or_repository: str,
    compiled_at: str,
    related_record_ids: tuple[str, ...] = (),
) -> ACTAHProvenance:
    if hasattr(record, "to_dict"):
        payload = record.to_dict()
    elif isinstance(record, Mapping):
        payload = dict(record)
    else:
        payload = {"value": str(record)}
    provenance = (
        payload.get("provenance") if isinstance(payload.get("provenance"), dict) else {}
    )
    return ACTAHProvenance(
        source_contract_type=source_contract_type,
        source_record_id=source_record_id,
        source_file_or_repository=source_file_or_repository,
        source_hash=stable_hash(payload),
        compiler_name=COMPILER_NAME,
        compiler_version=COMPILER_VERSION,
        compiled_at=compiled_at,
        trace_id=provenance.get("trace_id"),
        run_id=provenance.get("run_id"),
        related_record_ids=tuple(sorted(set(related_record_ids))),
    )


def node_from_source(
    *,
    node_type: ACTAHNodeType,
    canonical_source_id: str,
    scene_id: str,
    incident_id: str,
    plan_id: str,
    plan_version_id: str,
    status: AssuranceStatus,
    is_hard: bool,
    criticality: float | str | None,
    confidence: float | None,
    authority_source: str | None,
    valid_from: str | None,
    valid_until: str | None,
    observed_at: str | None,
    issued_at: str | None,
    revoked_at: str | None,
    source_version: str | None,
    snapshot_id: str | None,
    provenance: ACTAHProvenance,
    payload: dict[str, Any],
) -> ACTAHNode:
    return ACTAHNode(
        node_id=stable_node_id(
            node_type,
            canonical_source_id,
            plan_version_id,
            snapshot_id,
            source_version,
        ),
        node_type=node_type,
        canonical_source_id=canonical_source_id,
        scene_id=scene_id,
        incident_id=incident_id,
        plan_id=plan_id,
        plan_version_id=plan_version_id,
        status=status,
        is_hard=is_hard,
        criticality=criticality,
        confidence=confidence,
        authority_level=AuthorityLevel(
            authority_for_source(authority_source, node_type)
        ),
        valid_from=valid_from,
        valid_until=valid_until,
        observed_at=observed_at,
        issued_at=issued_at,
        revoked_at=revoked_at,
        source_version=source_version,
        snapshot_id=snapshot_id,
        provenance=provenance,
        payload=payload,
    )


__all__ = [
    "COMPILER_NAME",
    "COMPILER_VERSION",
    "node_from_source",
    "payload_for",
    "provenance_from_record",
    "status_from_dependency",
]
