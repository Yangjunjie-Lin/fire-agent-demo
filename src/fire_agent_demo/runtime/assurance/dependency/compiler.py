"""Single canonical deterministic Dependency Compiler."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Sequence

from ..contracts import (
    DEPENDENCY_COMPILATION_REPORT_SCHEMA_VERSION,
    AssuranceCertificate,
    DependencyCompilationReport,
    NormalizedAssuranceRuntimeResult,
    PlanDependency,
    PlanVersion,
    StateSnapshot,
)
from ..contracts.common import stable_hash, stable_record_hash, utc_iso
from .audit import build_audit_manifest
from .canonical import compile_plan_dependencies
from .completeness import build_completeness_report
from .config import DependencyCompilerConfig
from .contracts import (
    DependencyCandidate,
    DependencyCompilationAuditManifest,
    DependencyCompletenessReport,
    DependencyExpectation,
    DependencySourceBundle,
    LogicalGroupRecord,
)
from .criticality import compile_criticality
from .deduplication import deduplicate_candidates
from .expectations import build_expected_dependencies
from .extractors import DETERMINISTIC_EXTRACTORS
from .extractors.common import ExtractionContext
from .grouping import compile_logical_groups
from .normalization import normalize_candidates
from .source_bundle import build_dependency_source_bundle
from .validation import validate_candidates


@dataclass(frozen=True, slots=True)
class DependencyCompilationResult:
    plan_version_id: str
    source_bundle: DependencySourceBundle
    candidates: tuple[DependencyCandidate, ...]
    validated_candidates: tuple[DependencyCandidate, ...]
    rejected_candidates: tuple[DependencyCandidate, ...]
    conflicted_candidates: tuple[DependencyCandidate, ...]
    compiled_dependencies: tuple[PlanDependency, ...]
    logical_groups: tuple[LogicalGroupRecord, ...]
    expected_dependencies: tuple[DependencyExpectation, ...]
    completeness_report: DependencyCompletenessReport
    legacy_compilation_report: DependencyCompilationReport
    audit_manifest: DependencyCompilationAuditManifest
    compiler_version: str
    compilation_hash: str
    status: str
    warnings: tuple[str, ...]
    errors: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_version_id": self.plan_version_id,
            "source_bundle": self.source_bundle.to_dict(),
            "candidates": [item.to_dict() for item in self.candidates],
            "validated_candidates": [
                item.to_dict() for item in self.validated_candidates
            ],
            "rejected_candidates": [
                item.to_dict() for item in self.rejected_candidates
            ],
            "conflicted_candidates": [
                item.to_dict() for item in self.conflicted_candidates
            ],
            "compiled_dependencies": [
                item.to_dict() for item in self.compiled_dependencies
            ],
            "logical_groups": [item.to_dict() for item in self.logical_groups],
            "expected_dependencies": [
                item.to_dict() for item in self.expected_dependencies
            ],
            "completeness_report": self.completeness_report.to_dict(),
            "legacy_compilation_report": self.legacy_compilation_report.to_dict(),
            "audit_manifest": self.audit_manifest.to_dict(),
            "compiler_version": self.compiler_version,
            "compilation_hash": self.compilation_hash,
            "status": self.status,
            "warnings": list(self.warnings),
            "errors": list(self.errors),
        }


def _legacy_report(
    *,
    plan_version_id: str,
    completeness: DependencyCompletenessReport,
    warnings: tuple[str, ...],
    errors: tuple[str, ...],
    created_at: str,
    trace_id: str,
    run_id: str,
) -> DependencyCompilationReport:
    payload = {
        "plan_version_id": plan_version_id,
        "status": completeness.status,
        "expected_dependency_categories": list(
            completeness.expected_dependency_categories
        ),
        "compiled_dependency_categories": list(
            completeness.compiled_dependency_categories
        ),
        "missing_dependency_categories": list(
            completeness.missing_dependency_categories
        ),
        "critical_missing_dependencies": list(
            completeness.missing_critical_dependencies
        ),
        "warnings": list(warnings),
        "errors": list(errors),
        "report_hash": "",
        "schema_version": DEPENDENCY_COMPILATION_REPORT_SCHEMA_VERSION,
        "created_at": created_at,
        "updated_at": created_at,
        "source": "canonical_dependency_compiler",
        "provenance": {"trace_id": trace_id, "run_id": run_id},
        "metadata": {},
    }
    payload["report_hash"] = stable_record_hash(
        payload, exclude=("report_hash", "created_at", "updated_at")
    )
    return DependencyCompilationReport(**payload)


class DependencyCompiler:
    """Extract, validate and compile dependencies without approval authority."""

    def __init__(self, *, clock: Callable[[], Any]):
        self.clock = clock

    def compile(
        self,
        *,
        plan_version: PlanVersion,
        normalized_runtime_result: NormalizedAssuranceRuntimeResult,
        state_snapshot: StateSnapshot | None,
        certificates: Sequence[AssuranceCertificate] = (),
        source_bundle: DependencySourceBundle | None = None,
        config: DependencyCompilerConfig | None = None,
    ) -> DependencyCompilationResult:
        del certificates
        config = config or DependencyCompilerConfig()
        created_at = utc_iso(self.clock())
        bundle = source_bundle or build_dependency_source_bundle(
            normalized_runtime_result,
            state_snapshot=state_snapshot,
        )
        context = ExtractionContext(
            normalized=normalized_runtime_result,
            plan=plan_version,
            snapshot=state_snapshot,
            source_bundle=bundle,
            config=config,
            created_at=created_at,
        )
        raw: list[DependencyCandidate] = []
        extractor_versions: dict[str, str] = {}
        counts: dict[str, int] = {}
        for extractor in DETERMINISTIC_EXTRACTORS:
            extracted = tuple(extractor.extract(context))
            extractor_versions[extractor.name] = extractor.version
            counts[extractor.name] = len(extracted)
            raw.extend(extracted)
        normalized = normalize_candidates(
            tuple(raw),
            source_bundle=bundle,
            plan_steps=tuple(plan_version.plan_steps),
        )
        deduplication = deduplicate_candidates(normalized)
        critical = compile_criticality(deduplication.candidates)
        validated = validate_candidates(
            critical,
            config=config,
            plan_snapshot_id=plan_version.based_on_snapshot_id,
            now=datetime.fromisoformat(created_at),
        )
        grouped_candidates, logical_groups = compile_logical_groups(validated)
        dependencies = compile_plan_dependencies(
            plan=plan_version,
            candidates=grouped_candidates,
            logical_groups=logical_groups,
        )
        expectations = build_expected_dependencies(
            plan_steps=tuple(plan_version.plan_steps),
            plan_version_id=plan_version.plan_version_id,
            snapshot_id=plan_version.based_on_snapshot_id,
            mandatory_actions=tuple(normalized_runtime_result.mandatory_actions),
            forbidden_actions=tuple(normalized_runtime_result.forbidden_actions),
            blocked_actions=tuple(normalized_runtime_result.blocked_actions),
            source_bundle=bundle,
        )
        completeness = build_completeness_report(
            plan_version_id=plan_version.plan_version_id,
            expectations=expectations,
            candidates=grouped_candidates,
            dependencies=dependencies,
        )
        rejected = tuple(
            item for item in grouped_candidates if item.candidate_status == "REJECTED"
        )
        conflicted = tuple(
            item for item in grouped_candidates if item.candidate_status == "CONFLICTED"
        )
        validated_only = tuple(
            item for item in grouped_candidates if item.candidate_status == "VALIDATED"
        )
        warnings = tuple(
            sorted(
                {
                    *(
                        warning
                        for item in grouped_candidates
                        for warning in item.warnings
                    ),
                    *(
                        f"duplicate_candidate:{item}"
                        for item in deduplication.duplicate_candidate_ids
                    ),
                }
            )
        )
        errors = tuple(
            sorted(
                {reason for item in rejected for reason in item.validation_reason_codes}
            )
        )
        compilation_hash = stable_hash(
            {
                "plan_hash": plan_version.plan_hash,
                "config_hash": config.config_hash(),
                "source_bundle_hash": bundle.bundle_hash(),
                "candidate_statuses": sorted(
                    (item.candidate_id, item.candidate_status, item.proposed_status)
                    for item in grouped_candidates
                ),
                "dependency_hashes": sorted(
                    item.dependency_hash() for item in dependencies
                ),
                "completeness_hash": completeness.report_hash,
            }
        )
        legacy_report = _legacy_report(
            plan_version_id=plan_version.plan_version_id,
            completeness=completeness,
            warnings=warnings,
            errors=errors,
            created_at=created_at,
            trace_id=normalized_runtime_result.trace_id,
            run_id=normalized_runtime_result.run_id,
        )
        manifest = build_audit_manifest(
            run_id=normalized_runtime_result.run_id,
            trace_id=normalized_runtime_result.trace_id,
            plan_version_id=plan_version.plan_version_id,
            snapshot_id=plan_version.based_on_snapshot_id,
            compiler_name=config.compiler_name,
            compiler_version=config.compiler_version,
            config_hash=config.config_hash(),
            source_bundle_hash=bundle.bundle_hash(),
            extractor_versions=extractor_versions,
            candidate_count_by_extractor=counts,
            candidates=grouped_candidates,
            dependencies=dependencies,
            logical_groups=logical_groups,
            completeness=completeness,
            validation_error_codes=errors,
            warnings=warnings,
            compilation_hash=compilation_hash,
            created_at=created_at,
        )
        return DependencyCompilationResult(
            plan_version_id=plan_version.plan_version_id,
            source_bundle=bundle,
            candidates=grouped_candidates,
            validated_candidates=validated_only,
            rejected_candidates=rejected,
            conflicted_candidates=conflicted,
            compiled_dependencies=dependencies,
            logical_groups=logical_groups,
            expected_dependencies=expectations,
            completeness_report=completeness,
            legacy_compilation_report=legacy_report,
            audit_manifest=manifest,
            compiler_version=config.compiler_version,
            compilation_hash=compilation_hash,
            status=completeness.status,
            warnings=warnings,
            errors=errors,
        )


__all__ = ["DependencyCompilationResult", "DependencyCompiler"]
