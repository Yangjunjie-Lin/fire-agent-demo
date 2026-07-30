"""Deterministic relation, authority, scope and temporal candidate validation."""

from __future__ import annotations

from datetime import datetime

from ..contracts.common import parse_utc_iso
from ..graph.enums import ACTAHNodeType, ACTAHRelationType, LogicalOperator
from ..graph.semantics import (
    ThresholdSpec,
    logical_operator_is_compatible,
    relation_is_compatible,
)
from .config import DependencyCompilerConfig
from .contracts import DependencyCandidate
from .enums import (
    CandidateStatus,
    CompilerErrorType,
    SourceClassification,
    TemporalValidationStatus,
)


def _authority_valid(
    candidate: DependencyCandidate, config: DependencyCompilerConfig
) -> tuple[bool, str | None]:
    classification = candidate.source_classification
    authority = str(candidate.authority_level or "").lower()
    if "agent_brain" in authority:
        return False, "AGENT_BRAIN_CANDIDATE_ONLY"
    if classification in {
        SourceClassification.CANDIDATE_ONLY.value,
        SourceClassification.NON_AUTHORITATIVE.value,
        SourceClassification.UNAVAILABLE.value,
    }:
        return False, CompilerErrorType.AUTHORITY_REJECTION.value
    if (
        candidate.dependency_type == "RULE"
        and classification == SourceClassification.AUTHORITATIVE.value
    ):
        if not any(value in authority for value in config.allowed_rule_authorities):
            return False, CompilerErrorType.AUTHORITY_REJECTION.value
    if (
        candidate.dependency_type == "EVIDENCE"
        and classification == SourceClassification.AUTHORITATIVE.value
    ):
        if not any(value in authority for value in config.allowed_evidence_authorities):
            return False, CompilerErrorType.AUTHORITY_REJECTION.value
    if (
        candidate.dependency_type == "STATE"
        and classification == SourceClassification.AUTHORITATIVE.value
    ):
        if not any(value in authority for value in config.allowed_state_authorities):
            return False, CompilerErrorType.AUTHORITY_REJECTION.value
    if (
        candidate.dependency_type == "CONFIRMATION"
        and "human_confirmation" not in authority
        and "hitl" not in authority
    ):
        return False, CompilerErrorType.AUTHORITY_REJECTION.value
    if candidate.dependency_type == "RELEASE_OBLIGATION" and not any(
        value in authority for value in ("final_gate", "escp_verified")
    ):
        return False, CompilerErrorType.AUTHORITY_REJECTION.value
    return True, None


def _temporal_status(
    candidate: DependencyCandidate,
    *,
    plan_snapshot_id: str | None,
    now: datetime,
) -> tuple[TemporalValidationStatus, str | None]:
    if (
        candidate.snapshot_id
        and plan_snapshot_id
        and candidate.snapshot_id != plan_snapshot_id
    ):
        return TemporalValidationStatus.SNAPSHOT_MISMATCH, "SNAPSHOT_MISMATCH"
    if candidate.valid_from and parse_utc_iso(candidate.valid_from) > now:
        return TemporalValidationStatus.FUTURE, "SOURCE_NOT_YET_VALID"
    if candidate.valid_until and parse_utc_iso(candidate.valid_until) <= now:
        return TemporalValidationStatus.EXPIRED, "SOURCE_EXPIRED"
    if "invalid_timestamp" in candidate.warnings:
        return TemporalValidationStatus.UNKNOWN, "INVALID_SOURCE_TIMESTAMP"
    if "stale_state" in candidate.warnings:
        return TemporalValidationStatus.EXPIRED, "STALE_STATE"
    if (
        candidate.valid_from
        or candidate.valid_until
        or candidate.source_version
        or candidate.snapshot_id
    ):
        return TemporalValidationStatus.VALID, None
    return TemporalValidationStatus.UNKNOWN, None


def validate_candidates(
    candidates: tuple[DependencyCandidate, ...],
    *,
    config: DependencyCompilerConfig,
    plan_snapshot_id: str | None,
    now: datetime,
) -> tuple[DependencyCandidate, ...]:
    result = []
    for candidate in candidates:
        reasons = set(candidate.validation_reason_codes)
        warnings = set(candidate.warnings)
        status = candidate.candidate_status
        proposed = candidate.proposed_status
        temporal, temporal_reason = _temporal_status(
            candidate, plan_snapshot_id=plan_snapshot_id, now=now
        )
        if temporal_reason:
            reasons.add(CompilerErrorType.TEMPORAL_VALIDITY_ERROR.value)
            warnings.add(temporal_reason)
        try:
            source_type = ACTAHNodeType(candidate.source_node_type)
            target_type = ACTAHNodeType(candidate.target_node_type)
            relation = ACTAHRelationType(candidate.relation_type)
            operator = LogicalOperator(candidate.proposed_logical_operator)
        except ValueError:
            reasons.add(CompilerErrorType.RELATION_TYPE_ERROR.value)
            status = CandidateStatus.REJECTED.value
        else:
            if not relation_is_compatible(relation, source_type, target_type):
                reasons.add(CompilerErrorType.RELATION_TYPE_ERROR.value)
                status = CandidateStatus.REJECTED.value
            if not logical_operator_is_compatible(operator, relation):
                reasons.add(CompilerErrorType.LOGICAL_GROUP_ERROR.value)
                status = CandidateStatus.REJECTED.value
            if candidate.threshold_spec is not None:
                try:
                    ThresholdSpec.from_dict(candidate.threshold_spec)
                except Exception:
                    reasons.add(CompilerErrorType.LOGICAL_GROUP_ERROR.value)
                    status = CandidateStatus.REJECTED.value
        authority_ok, authority_reason = _authority_valid(candidate, config)
        if not authority_ok:
            reasons.add(authority_reason or CompilerErrorType.AUTHORITY_REJECTION.value)
            if status != CandidateStatus.REJECTED.value:
                status = CandidateStatus.REQUIRES_REVIEW.value
                proposed = "UNKNOWN"
        if temporal in {
            TemporalValidationStatus.EXPIRED,
            TemporalValidationStatus.FUTURE,
            TemporalValidationStatus.SNAPSHOT_MISMATCH,
            TemporalValidationStatus.VERSION_MISMATCH,
        }:
            if status != CandidateStatus.REJECTED.value:
                status = CandidateStatus.REQUIRES_REVIEW.value
            proposed = (
                "INVALID"
                if candidate.dependency_type in {"RULE", "CONFIRMATION"}
                and temporal is TemporalValidationStatus.EXPIRED
                else "UNKNOWN"
            )
        if (
            config.require_source_version_for_critical
            and candidate.proposed_criticality == "CRITICAL"
            and not candidate.source_version
            and candidate.dependency_type
            in {"RULE", "EVIDENCE", "STATE", "CONFIRMATION", "RESOURCE", "AUTHORITY"}
        ):
            reasons.add(CompilerErrorType.SOURCE_VERSION_MISMATCH.value)
            if status != CandidateStatus.REJECTED.value:
                status = CandidateStatus.REQUIRES_REVIEW.value
                proposed = "UNKNOWN"
        if (
            candidate.relation_type == "SUPPORTS"
            and candidate.dependency_type in {"RULE", "EVIDENCE", "STATE"}
            and proposed == "VALID"
        ):
            threshold = (
                config.critical_support_score_threshold
                if candidate.is_hard
                else config.support_score_threshold
            )
            if candidate.confidence is None or candidate.confidence < threshold:
                reasons.add("SUPPORT_THRESHOLD_NOT_MET")
                status = CandidateStatus.REQUIRES_REVIEW.value
                proposed = "UNKNOWN"
        if proposed == "CONFLICTED":
            status = CandidateStatus.CONFLICTED.value
        elif proposed == "UNKNOWN" and status not in {
            CandidateStatus.REJECTED.value,
            CandidateStatus.CONFLICTED.value,
        }:
            status = CandidateStatus.REQUIRES_REVIEW.value
        elif status == CandidateStatus.NORMALIZED.value:
            status = CandidateStatus.VALIDATED.value
        result.append(
            candidate.evolve(
                proposed_status=proposed,
                temporal_validation_status=temporal.value,
                candidate_status=status,
                warnings=tuple(sorted(warnings)),
                validation_reason_codes=tuple(sorted(reasons)),
            )
        )
    return tuple(sorted(result, key=lambda item: item.candidate_id))


__all__ = ["validate_candidates"]
