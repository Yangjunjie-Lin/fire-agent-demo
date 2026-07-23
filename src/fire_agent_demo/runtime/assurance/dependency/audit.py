"""Stable audit manifest construction for dependency compilation."""

from __future__ import annotations

from collections import Counter

from ..contracts import PlanDependency
from .contracts import (
    AUDIT_MANIFEST_SCHEMA_VERSION,
    DependencyCandidate,
    DependencyCompilationAuditManifest,
    DependencyCompletenessReport,
    LogicalGroupRecord,
)
from .enums import CandidateStatus


def build_audit_manifest(
    *,
    run_id: str,
    trace_id: str,
    plan_version_id: str,
    snapshot_id: str | None,
    compiler_name: str,
    compiler_version: str,
    config_hash: str,
    source_bundle_hash: str,
    extractor_versions: dict[str, str],
    candidate_count_by_extractor: dict[str, int],
    candidates: tuple[DependencyCandidate, ...],
    dependencies: tuple[PlanDependency, ...],
    logical_groups: tuple[LogicalGroupRecord, ...],
    completeness: DependencyCompletenessReport,
    validation_error_codes: tuple[str, ...],
    warnings: tuple[str, ...],
    compilation_hash: str,
    created_at: str,
) -> DependencyCompilationAuditManifest:
    status_counts = Counter(item.current_status for item in dependencies)
    criticality_counts = Counter(item.criticality for item in dependencies)
    return DependencyCompilationAuditManifest(
        run_id=run_id,
        trace_id=trace_id,
        plan_version_id=plan_version_id,
        snapshot_id=snapshot_id,
        compiler_name=compiler_name,
        compiler_version=compiler_version,
        config_hash=config_hash,
        source_bundle_hash=source_bundle_hash,
        extractor_versions=dict(sorted(extractor_versions.items())),
        candidate_count_by_extractor=dict(sorted(candidate_count_by_extractor.items())),
        validated_count=sum(
            item.candidate_status == CandidateStatus.VALIDATED.value
            for item in candidates
        ),
        rejected_count=sum(
            item.candidate_status == CandidateStatus.REJECTED.value
            for item in candidates
        ),
        conflicted_count=sum(
            item.candidate_status == CandidateStatus.CONFLICTED.value
            for item in candidates
        ),
        compiled_count=len(dependencies),
        dependency_count_by_type=dict(
            sorted(Counter(item.dependency_type for item in dependencies).items())
        ),
        relation_count=dict(
            sorted(Counter(item.relation_type for item in dependencies).items())
        ),
        logical_group_count=dict(
            sorted(Counter(item.logical_operator for item in logical_groups).items())
        ),
        status_count=dict(sorted(status_counts.items())),
        criticality_count=dict(sorted(criticality_counts.items())),
        missing_critical_dependencies=completeness.missing_critical_dependencies,
        missing_hard_blockers=completeness.missing_hard_blockers,
        completeness_status=completeness.status,
        validation_error_codes=tuple(sorted(set(validation_error_codes))),
        warnings=tuple(sorted(set(warnings))),
        compilation_hash=compilation_hash,
        created_at=created_at,
        schema_version=AUDIT_MANIFEST_SCHEMA_VERSION,
    )


__all__ = ["build_audit_manifest"]
