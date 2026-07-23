"""Shared immutable extractor context and candidate factory."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from typing import Any, Mapping

from ...contracts import NormalizedAssuranceRuntimeResult, PlanVersion, StateSnapshot
from ...contracts.common import canonical_json, stable_hash, utc_iso
from ..config import DependencyCompilerConfig
from ..contracts import (
    CANDIDATE_SCHEMA_VERSION,
    DependencyCandidate,
    DependencySourceBundle,
    stable_candidate_id,
)
from ..enums import CandidateStatus, SourceClassification, TemporalValidationStatus


@dataclass(frozen=True, slots=True)
class ExtractionContext:
    normalized: NormalizedAssuranceRuntimeResult
    plan: PlanVersion
    snapshot: StateSnapshot | None
    source_bundle: DependencySourceBundle
    config: DependencyCompilerConfig
    created_at: str

    @property
    def catalog(self) -> dict[str, dict[str, Any]]:
        return {
            str(item.get("action_id")): item
            for item in self.source_bundle.action_catalog
            if item.get("action_id")
        }

    @property
    def steps(self) -> tuple[dict[str, Any], ...]:
        return tuple(self.plan.plan_steps)

    def steps_for_action(self, action_id: str) -> tuple[dict[str, Any], ...]:
        return tuple(
            step for step in self.steps if str(step.get("action_id")) == action_id
        )


def text(value: Any) -> str | None:
    if value is None:
        return None
    result = str(value).strip()
    return result or None


def records(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in value if isinstance(item, dict)]


def string_values(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,) if value.strip() else ()
    if not isinstance(value, (list, tuple, set)):
        return ()
    return tuple(sorted({str(item) for item in value if str(item).strip()}))


def source_version(record: Mapping[str, Any]) -> str | None:
    return text(
        record.get("source_version")
        or record.get("version")
        or record.get("document_version")
        or record.get("source_hash")
        or record.get("content_sha256")
    )


def confidence(record: Mapping[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = record.get(key)
        if value is None or isinstance(value, bool):
            continue
        try:
            return round(max(0.0, min(1.0, float(value))), 6)
        except (TypeError, ValueError):
            continue
    return None


def candidate_time(value: Any) -> tuple[str | None, tuple[str, ...]]:
    if value in (None, ""):
        return None, ()
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime.combine(value, time.min, tzinfo=timezone.utc)
    if isinstance(value, str) and len(value) == 10:
        try:
            value = datetime.combine(
                date.fromisoformat(value), time.min, tzinfo=timezone.utc
            )
        except ValueError:
            return None, ("invalid_timestamp",)
    try:
        return utc_iso(value), ()
    except (TypeError, ValueError):
        return None, ("invalid_timestamp",)


def make_candidate(
    context: ExtractionContext,
    *,
    extractor_name: str,
    extractor_version: str,
    source_record: Mapping[str, Any],
    source_contract_type: str,
    source_record_id: str,
    dependency_type: str,
    dependency_source_id: str,
    relation_type: str,
    source_node_type: str,
    target_node_type: str = "ACTION",
    plan_step_id: str | None = None,
    action_id: str | None = None,
    logical_group_key: str | None = None,
    logical_operator: str = "NONE",
    threshold_spec: dict[str, Any] | None = None,
    is_hard: bool | None = None,
    criticality: str | None = None,
    candidate_confidence: float | None = None,
    authority_level: str | None = None,
    source_classification: str = SourceClassification.DERIVED_DETERMINISTIC.value,
    valid_from: str | None = None,
    valid_until: str | None = None,
    candidate_source_version: str | None = None,
    snapshot_id: str | None = None,
    proposed_status: str = "UNKNOWN",
    candidate_status: str = CandidateStatus.EXTRACTED.value,
    warnings: tuple[str, ...] = (),
    provenance_extra: Mapping[str, Any] | None = None,
) -> DependencyCandidate:
    source_payload = dict(source_record)
    canonical_json(source_payload)
    normalized_from, from_warnings = candidate_time(valid_from)
    normalized_until, until_warnings = candidate_time(valid_until)
    payload: dict[str, Any] = {
        "candidate_id": "PENDING",
        "scene_id": context.plan.scene_id,
        "incident_id": context.plan.incident_id,
        "plan_id": context.plan.plan_id,
        "plan_version_id": context.plan.plan_version_id,
        "plan_step_id": plan_step_id,
        "action_id": action_id,
        "dependency_type": dependency_type,
        "dependency_source_id": dependency_source_id,
        "relation_type": relation_type,
        "source_node_type": source_node_type,
        "target_node_type": target_node_type,
        "proposed_logical_group_key": logical_group_key,
        "proposed_logical_operator": logical_operator,
        "threshold_spec": threshold_spec,
        "is_hard": is_hard,
        "proposed_criticality": criticality,
        "confidence": candidate_confidence,
        "authority_level": authority_level,
        "source_classification": source_classification,
        "valid_from": normalized_from,
        "valid_until": normalized_until,
        "source_version": candidate_source_version,
        "snapshot_id": snapshot_id,
        "proposed_status": proposed_status,
        "temporal_validation_status": TemporalValidationStatus.UNKNOWN.value,
        "extraction_method": "structured_deterministic_extraction",
        "extractor_name": extractor_name,
        "extractor_version": extractor_version,
        "source_contract_type": source_contract_type,
        "source_record_id": source_record_id,
        "source_hash": stable_hash(source_payload),
        "candidate_status": candidate_status,
        "warnings": tuple(sorted(set(warnings + from_warnings + until_warnings))),
        "validation_reason_codes": (),
        "schema_version": CANDIDATE_SCHEMA_VERSION,
        "created_at": utc_iso(context.created_at),
        "updated_at": utc_iso(context.created_at),
        "source": extractor_name,
        "provenance": {
            "trace_id": context.normalized.trace_id,
            "run_id": context.normalized.run_id,
            "source_record_hash": stable_hash(source_payload),
            "source_exists": bool(source_record_id),
            **dict(provenance_extra or {}),
        },
        "metadata": {},
    }
    payload["candidate_id"] = stable_candidate_id(payload)
    return DependencyCandidate(**payload)


__all__ = [
    "ExtractionContext",
    "confidence",
    "make_candidate",
    "records",
    "source_version",
    "string_values",
    "text",
]
