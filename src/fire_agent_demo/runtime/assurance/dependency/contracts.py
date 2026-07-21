"""Strict, serializable contracts for Prompt 5 dependency compilation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from ..contracts.common import (
    ContractValidationError,
    StrictContractMixin,
    canonical_json,
    parse_utc_iso,
    require_dict,
    require_enum,
    require_optional_text,
    require_probability,
    require_text,
    require_utc,
    stable_hash,
)
from ..contracts.dependency import (
    DEPENDENCY_STATUSES,
    DEPENDENCY_TYPES,
    LOGICAL_OPERATORS,
    RELATION_TYPES,
)
from .enums import (
    CandidateStatus,
    CompilationStatus,
    DependencyCriticality,
    SourceClassification,
    TemporalValidationStatus,
)


CANDIDATE_SCHEMA_VERSION = "a-cham-dependency-candidate-v1"
SOURCE_BUNDLE_SCHEMA_VERSION = "a-cham-dependency-source-bundle-v1"
EXPECTATION_SCHEMA_VERSION = "a-cham-dependency-expectation-v1"
LOGICAL_GROUP_SCHEMA_VERSION = "a-cham-dependency-logical-group-v1"
COMPLETENESS_SCHEMA_VERSION = "a-cham-dependency-completeness-v1"
AUDIT_MANIFEST_SCHEMA_VERSION = "a-cham-dependency-audit-manifest-v1"
COMPILATION_RECORD_SCHEMA_VERSION = "a-cham-dependency-compilation-record-v1"
COMPILER_NAME = "a_cham_dependency_compiler"
COMPILER_VERSION = "1.0.0"


def _tuple_text(values: Any, field: str) -> tuple[str, ...]:
    if not isinstance(values, (list, tuple)):
        raise ContractValidationError(f"{field} must be a list or tuple")
    result = tuple(require_text(item, f"{field}[]") for item in values)
    if len(result) != len(set(result)):
        raise ContractValidationError(f"{field} must contain unique values")
    return result


def _optional_utc(value: Any, field: str) -> None:
    if value is not None:
        require_utc(value, field)


def candidate_identity(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Identity excludes lifecycle state but retains version and source lineage."""
    return {
        "scene_id": payload.get("scene_id"),
        "incident_id": payload.get("incident_id"),
        "plan_id": payload.get("plan_id"),
        "plan_version_id": payload.get("plan_version_id"),
        "plan_step_id": payload.get("plan_step_id"),
        "action_id": payload.get("action_id"),
        "dependency_type": payload.get("dependency_type"),
        "dependency_source_id": payload.get("dependency_source_id"),
        "relation_type": payload.get("relation_type"),
        "proposed_logical_group_key": payload.get("proposed_logical_group_key"),
        "proposed_logical_operator": payload.get("proposed_logical_operator"),
        "threshold_spec": payload.get("threshold_spec"),
        "source_version": payload.get("source_version"),
        "snapshot_id": payload.get("snapshot_id"),
        "valid_from": payload.get("valid_from"),
        "valid_until": payload.get("valid_until"),
        "authority_level": payload.get("authority_level"),
        "source_hash": payload.get("source_hash"),
        "extractor_name": payload.get("extractor_name"),
        "extractor_version": payload.get("extractor_version"),
    }


def stable_candidate_id(payload: Mapping[str, Any]) -> str:
    return f"DCAND_{stable_hash(candidate_identity(payload))[:24].upper()}"


@dataclass(frozen=True, slots=True)
class DependencyCandidate(StrictContractMixin):
    candidate_id: str
    scene_id: str
    incident_id: str
    plan_id: str
    plan_version_id: str
    plan_step_id: str | None
    action_id: str | None
    dependency_type: str
    dependency_source_id: str
    relation_type: str
    source_node_type: str
    target_node_type: str
    proposed_logical_group_key: str | None
    proposed_logical_operator: str
    threshold_spec: dict[str, Any] | None
    is_hard: bool | None
    proposed_criticality: str | None
    confidence: float | None
    authority_level: str | None
    source_classification: str
    valid_from: str | None
    valid_until: str | None
    source_version: str | None
    snapshot_id: str | None
    proposed_status: str
    temporal_validation_status: str
    extraction_method: str
    extractor_name: str
    extractor_version: str
    source_contract_type: str
    source_record_id: str
    source_hash: str
    candidate_status: str
    warnings: tuple[str, ...]
    validation_reason_codes: tuple[str, ...]
    schema_version: str
    created_at: str
    updated_at: str
    source: str
    provenance: dict[str, Any]
    metadata: dict[str, Any]

    def __post_init__(self) -> None:
        self.validate()

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "DependencyCandidate":
        normalized = dict(payload)
        for field in ("warnings", "validation_reason_codes"):
            if isinstance(normalized.get(field), list):
                normalized[field] = tuple(normalized[field])
        return StrictContractMixin.from_dict.__func__(cls, normalized)

    def validate(self) -> None:
        for field in (
            "candidate_id",
            "scene_id",
            "incident_id",
            "plan_id",
            "plan_version_id",
            "dependency_source_id",
            "source_node_type",
            "target_node_type",
            "extraction_method",
            "extractor_name",
            "extractor_version",
            "source_contract_type",
            "source_record_id",
            "source_hash",
            "source",
        ):
            require_text(getattr(self, field), f"DependencyCandidate.{field}")
        require_optional_text(self.plan_step_id, "DependencyCandidate.plan_step_id")
        require_optional_text(self.action_id, "DependencyCandidate.action_id")
        require_optional_text(
            self.proposed_logical_group_key,
            "DependencyCandidate.proposed_logical_group_key",
        )
        require_enum(self.dependency_type, "dependency_type", DEPENDENCY_TYPES)
        require_enum(self.relation_type, "relation_type", RELATION_TYPES)
        require_enum(
            self.proposed_logical_operator,
            "proposed_logical_operator",
            LOGICAL_OPERATORS,
        )
        require_enum(self.proposed_status, "proposed_status", DEPENDENCY_STATUSES)
        require_enum(
            self.candidate_status,
            "candidate_status",
            {item.value for item in CandidateStatus},
        )
        require_enum(
            self.source_classification,
            "source_classification",
            {item.value for item in SourceClassification},
        )
        require_enum(
            self.temporal_validation_status,
            "temporal_validation_status",
            {item.value for item in TemporalValidationStatus},
        )
        if self.proposed_criticality is not None:
            require_enum(
                self.proposed_criticality,
                "proposed_criticality",
                {item.value for item in DependencyCriticality},
            )
        if self.confidence is not None:
            require_probability(self.confidence, "DependencyCandidate.confidence")
        if self.authority_level is not None:
            require_text(self.authority_level, "DependencyCandidate.authority_level")
        _optional_utc(self.valid_from, "DependencyCandidate.valid_from")
        _optional_utc(self.valid_until, "DependencyCandidate.valid_until")
        if self.valid_from and self.valid_until:
            if parse_utc_iso(self.valid_from) > parse_utc_iso(self.valid_until):
                raise ContractValidationError("candidate validity interval is reversed")
        if self.threshold_spec is not None:
            canonical_json(require_dict(self.threshold_spec, "threshold_spec"))
        _tuple_text(self.warnings, "DependencyCandidate.warnings")
        _tuple_text(
            self.validation_reason_codes,
            "DependencyCandidate.validation_reason_codes",
        )
        canonical_json(require_dict(self.provenance, "DependencyCandidate.provenance"))
        canonical_json(require_dict(self.metadata, "DependencyCandidate.metadata"))
        require_utc(self.created_at, "DependencyCandidate.created_at")
        require_utc(self.updated_at, "DependencyCandidate.updated_at")
        if self.schema_version != CANDIDATE_SCHEMA_VERSION:
            raise ContractValidationError("unsupported DependencyCandidate schema")
        if self.candidate_id != stable_candidate_id(self.to_dict()):
            raise ContractValidationError("DependencyCandidate.candidate_id mismatch")
        if self.proposed_logical_operator == "NONE":
            if self.proposed_logical_group_key is not None:
                raise ContractValidationError("NONE candidate cannot declare a group")
        elif self.proposed_logical_group_key is None:
            raise ContractValidationError("logical candidate requires a group key")
        if (
            self.proposed_logical_operator == "THRESHOLD"
            and self.threshold_spec is None
        ):
            raise ContractValidationError("THRESHOLD candidate requires threshold_spec")
        if (
            self.proposed_logical_operator != "THRESHOLD"
            and self.threshold_spec is not None
        ):
            raise ContractValidationError("threshold_spec is only valid for THRESHOLD")

    def evolve(self, **changes: Any) -> "DependencyCandidate":
        payload = self.to_dict()
        payload.update(changes)
        payload["candidate_id"] = stable_candidate_id(payload)
        payload["warnings"] = tuple(payload["warnings"])
        payload["validation_reason_codes"] = tuple(payload["validation_reason_codes"])
        return DependencyCandidate(**payload)


@dataclass(frozen=True, slots=True)
class DependencySourceBundle(StrictContractMixin):
    action_catalog: tuple[dict[str, Any], ...]
    rule_registry: tuple[dict[str, Any], ...]
    evidence_registry: tuple[dict[str, Any], ...]
    state_records: tuple[dict[str, Any], ...]
    hitl_requirements: tuple[dict[str, Any], ...]
    hitl_receipts: tuple[dict[str, Any], ...]
    resource_versions: dict[str, str | None]
    release_policy: dict[str, Any]
    explicit_dependencies: tuple[dict[str, Any], ...]
    aliases: dict[str, str]
    schema_version: str = SOURCE_BUNDLE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        for field in (
            "action_catalog",
            "rule_registry",
            "evidence_registry",
            "state_records",
            "hitl_requirements",
            "hitl_receipts",
            "explicit_dependencies",
        ):
            for item in getattr(self, field):
                canonical_json(require_dict(item, f"DependencySourceBundle.{field}[]"))
        for key, value in self.resource_versions.items():
            require_text(key, "DependencySourceBundle.resource_versions key")
            if value is not None:
                require_text(value, "DependencySourceBundle.resource_versions value")
        canonical_json(require_dict(self.release_policy, "release_policy"))
        for alias, canonical in self.aliases.items():
            require_text(alias, "DependencySourceBundle.aliases key")
            require_text(canonical, "DependencySourceBundle.aliases value")
        if self.schema_version != SOURCE_BUNDLE_SCHEMA_VERSION:
            raise ContractValidationError("unsupported DependencySourceBundle schema")

    def bundle_hash(self) -> str:
        return stable_hash(self.to_dict())


@dataclass(frozen=True, slots=True)
class DependencyExpectation(StrictContractMixin):
    expectation_id: str
    plan_step_id: str | None
    action_id: str | None
    dependency_type: str
    dependency_source_id: str
    source_version: str | None
    relation_type: str
    logical_group_key: str | None
    logical_operator: str
    snapshot_id: str | None
    valid_from: str | None
    valid_until: str | None
    expected_status: str
    expected_temporal_status: str
    expected_authority_classification: str
    is_critical: bool
    is_hard_blocker: bool
    source_basis: str
    schema_version: str = EXPECTATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        require_text(self.expectation_id, "DependencyExpectation.expectation_id")
        require_optional_text(self.plan_step_id, "DependencyExpectation.plan_step_id")
        require_optional_text(self.action_id, "DependencyExpectation.action_id")
        require_enum(self.dependency_type, "dependency_type", DEPENDENCY_TYPES)
        require_text(self.dependency_source_id, "dependency_source_id")
        require_enum(self.relation_type, "relation_type", RELATION_TYPES)
        require_enum(self.logical_operator, "logical_operator", LOGICAL_OPERATORS)
        require_enum(self.expected_status, "expected_status", DEPENDENCY_STATUSES)
        require_enum(
            self.expected_temporal_status,
            "expected_temporal_status",
            {item.value for item in TemporalValidationStatus},
        )
        require_enum(
            self.expected_authority_classification,
            "expected_authority_classification",
            {item.value for item in SourceClassification},
        )
        require_text(self.source_basis, "source_basis")
        _optional_utc(self.valid_from, "DependencyExpectation.valid_from")
        _optional_utc(self.valid_until, "DependencyExpectation.valid_until")
        if self.schema_version != EXPECTATION_SCHEMA_VERSION:
            raise ContractValidationError("unsupported expectation schema")

    def semantic_key(self) -> tuple[Any, ...]:
        return (
            self.plan_step_id,
            self.action_id,
            self.dependency_type,
            self.dependency_source_id,
            self.source_version,
            self.relation_type,
            self.logical_group_key,
            self.logical_operator,
            self.snapshot_id,
            self.valid_from,
            self.valid_until,
        )


@dataclass(frozen=True, slots=True)
class LogicalGroupRecord(StrictContractMixin):
    logical_group_id: str
    logical_group_key: str
    logical_operator: str
    plan_step_id: str | None
    action_id: str | None
    member_candidate_ids: tuple[str, ...]
    threshold_spec: dict[str, Any] | None
    valid: bool
    error_codes: tuple[str, ...]
    schema_version: str = LOGICAL_GROUP_SCHEMA_VERSION

    def __post_init__(self) -> None:
        require_text(self.logical_group_id, "LogicalGroupRecord.logical_group_id")
        require_text(self.logical_group_key, "LogicalGroupRecord.logical_group_key")
        require_enum(self.logical_operator, "logical_operator", LOGICAL_OPERATORS)
        _tuple_text(self.member_candidate_ids, "member_candidate_ids")
        _tuple_text(self.error_codes, "error_codes")
        if self.threshold_spec is not None:
            canonical_json(self.threshold_spec)
        if self.schema_version != LOGICAL_GROUP_SCHEMA_VERSION:
            raise ContractValidationError("unsupported logical group schema")


@dataclass(frozen=True, slots=True)
class DependencyCompletenessReport(StrictContractMixin):
    plan_version_id: str
    expected_dependency_categories: tuple[str, ...]
    compiled_dependency_categories: tuple[str, ...]
    missing_dependency_categories: tuple[str, ...]
    expected_critical_dependencies: tuple[str, ...]
    compiled_critical_dependencies: tuple[str, ...]
    missing_critical_dependencies: tuple[str, ...]
    hard_blocker_expectations: tuple[str, ...]
    compiled_hard_blockers: tuple[str, ...]
    missing_hard_blockers: tuple[str, ...]
    unresolved_candidates: tuple[str, ...]
    rejected_candidates: tuple[str, ...]
    conflicted_candidates: tuple[str, ...]
    per_action_completeness: dict[str, bool]
    per_plan_step_completeness: dict[str, bool]
    per_obligation_completeness: dict[str, bool]
    plan_level_completeness: bool
    dependency_completeness_assumption_satisfied: bool
    status: str
    reason_codes: tuple[str, ...]
    report_hash: str
    schema_version: str = COMPLETENESS_SCHEMA_VERSION

    def __post_init__(self) -> None:
        require_text(self.plan_version_id, "plan_version_id")
        require_enum(self.status, "status", {item.value for item in CompilationStatus})
        for field in (
            "expected_dependency_categories",
            "compiled_dependency_categories",
            "missing_dependency_categories",
            "expected_critical_dependencies",
            "compiled_critical_dependencies",
            "missing_critical_dependencies",
            "hard_blocker_expectations",
            "compiled_hard_blockers",
            "missing_hard_blockers",
            "unresolved_candidates",
            "rejected_candidates",
            "conflicted_candidates",
            "reason_codes",
        ):
            _tuple_text(getattr(self, field), field)
        canonical_json(self.per_action_completeness)
        canonical_json(self.per_plan_step_completeness)
        canonical_json(self.per_obligation_completeness)
        if self.schema_version != COMPLETENESS_SCHEMA_VERSION:
            raise ContractValidationError("unsupported completeness schema")
        expected = stable_hash(
            {
                key: value
                for key, value in self.to_dict().items()
                if key != "report_hash"
            }
        )
        if self.report_hash != expected:
            raise ContractValidationError("completeness report hash mismatch")


@dataclass(frozen=True, slots=True)
class DependencyCompilationAuditManifest(StrictContractMixin):
    run_id: str
    trace_id: str
    plan_version_id: str
    snapshot_id: str | None
    compiler_name: str
    compiler_version: str
    config_hash: str
    source_bundle_hash: str
    extractor_versions: dict[str, str]
    candidate_count_by_extractor: dict[str, int]
    validated_count: int
    rejected_count: int
    conflicted_count: int
    compiled_count: int
    dependency_count_by_type: dict[str, int]
    relation_count: dict[str, int]
    logical_group_count: dict[str, int]
    status_count: dict[str, int]
    criticality_count: dict[str, int]
    missing_critical_dependencies: tuple[str, ...]
    missing_hard_blockers: tuple[str, ...]
    completeness_status: str
    validation_error_codes: tuple[str, ...]
    warnings: tuple[str, ...]
    compilation_hash: str
    created_at: str
    schema_version: str = AUDIT_MANIFEST_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field in (
            "run_id",
            "trace_id",
            "plan_version_id",
            "compiler_name",
            "compiler_version",
            "config_hash",
            "source_bundle_hash",
            "compilation_hash",
        ):
            require_text(getattr(self, field), field)
        require_optional_text(self.snapshot_id, "snapshot_id")
        require_enum(
            self.completeness_status,
            "completeness_status",
            {item.value for item in CompilationStatus},
        )
        for value in (
            self.extractor_versions,
            self.candidate_count_by_extractor,
            self.dependency_count_by_type,
            self.relation_count,
            self.logical_group_count,
            self.status_count,
            self.criticality_count,
        ):
            canonical_json(value)
        _tuple_text(self.missing_critical_dependencies, "missing_critical_dependencies")
        _tuple_text(self.missing_hard_blockers, "missing_hard_blockers")
        _tuple_text(self.validation_error_codes, "validation_error_codes")
        _tuple_text(self.warnings, "warnings")
        require_utc(self.created_at, "created_at")
        if self.schema_version != AUDIT_MANIFEST_SCHEMA_VERSION:
            raise ContractValidationError("unsupported audit manifest schema")


@dataclass(frozen=True, slots=True)
class DependencyCompilationRecord(StrictContractMixin):
    compilation_id: str
    plan_version_id: str
    snapshot_id: str | None
    compiler_name: str
    compiler_version: str
    config_hash: str
    source_bundle_hash: str
    compilation_hash: str
    completeness_status: str
    completeness_report: dict[str, Any]
    audit_manifest: dict[str, Any]
    created_at: str
    schema_version: str = COMPILATION_RECORD_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field in (
            "compilation_id",
            "plan_version_id",
            "compiler_name",
            "compiler_version",
            "config_hash",
            "source_bundle_hash",
            "compilation_hash",
        ):
            require_text(getattr(self, field), field)
        require_optional_text(self.snapshot_id, "snapshot_id")
        require_enum(
            self.completeness_status,
            "completeness_status",
            {item.value for item in CompilationStatus},
        )
        canonical_json(self.completeness_report)
        canonical_json(self.audit_manifest)
        require_utc(self.created_at, "created_at")
        if self.schema_version != COMPILATION_RECORD_SCHEMA_VERSION:
            raise ContractValidationError("unsupported compilation record schema")


__all__ = [
    "AUDIT_MANIFEST_SCHEMA_VERSION",
    "CANDIDATE_SCHEMA_VERSION",
    "COMPILER_NAME",
    "COMPILER_VERSION",
    "COMPILATION_RECORD_SCHEMA_VERSION",
    "COMPLETENESS_SCHEMA_VERSION",
    "DependencyCandidate",
    "DependencyCompilationAuditManifest",
    "DependencyCompilationRecord",
    "DependencyCompletenessReport",
    "DependencyExpectation",
    "DependencySourceBundle",
    "LogicalGroupRecord",
    "candidate_identity",
    "stable_candidate_id",
]
