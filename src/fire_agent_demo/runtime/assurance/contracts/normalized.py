"""Strict intermediate contracts for Prompt 3 normalization and compilation."""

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
    require_text,
    require_utc,
    stable_record_hash,
    validate_common,
)


NORMALIZED_RUNTIME_SCHEMA_VERSION = "a-cham-normalized-runtime-result-v1"
DEPENDENCY_COMPILATION_REPORT_SCHEMA_VERSION = "a-cham-dependency-compilation-report-v1"
NORMALIZATION_STATUSES = frozenset({"COMPLETE", "PARTIAL", "INCOMPLETE", "INVALID"})
DEPENDENCY_COMPILATION_STATUSES = frozenset(
    {"COMPLETE", "PARTIAL", "INCOMPLETE", "INVALID"}
)
DEPENDENCY_CATEGORY_NAMES = frozenset(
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


def _text_list(value: Any, field: str) -> list[str]:
    values = require_list(value, field)
    result = []
    for item in values:
        result.append(require_text(item, f"{field}[]"))
    if len(result) != len(set(result)):
        raise ContractValidationError(f"{field} must contain unique values")
    return result


def _category_list(value: Any, field: str) -> list[str]:
    values = _text_list(value, field)
    for item in values:
        if item not in DEPENDENCY_CATEGORY_NAMES:
            raise ContractValidationError(
                f"{field} contains unsupported category {item!r}"
            )
    return values


@dataclass(frozen=True, slots=True)
class NormalizedAssuranceRuntimeResult(StrictContractMixin):
    scene_id: str
    incident_id: str
    trace_id: str
    run_id: str
    state_snapshot: dict[str, Any] | None
    selected_plan: dict[str, Any]
    plan_steps: list[dict[str, Any]]
    completed_step_ids: list[str]
    action_catalog: list[dict[str, Any]]
    action_supports: list[dict[str, Any]]
    action_preconditions: list[dict[str, Any]]
    action_ordering: list[dict[str, Any]]
    mandatory_actions: list[str]
    forbidden_actions: list[str]
    blocked_actions: list[str]
    escp_verification: dict[str, Any]
    safety_verification: dict[str, Any]
    hitl_requirements: list[dict[str, Any]]
    hitl_receipts: list[dict[str, Any]]
    final_gate_result: dict[str, Any]
    resource_bundle_version: str | None
    policy_bundle_version: str | None
    verifier_versions: dict[str, str]
    source_artifacts: dict[str, Any]
    expected_dependency_categories: list[str]
    normalization_status: str
    normalization_warnings: list[str]
    normalization_errors: list[str]
    schema_version: str
    created_at: str
    updated_at: str
    source: str
    provenance: dict[str, Any]
    metadata: dict[str, Any]
    real_world_execution_allowed: bool

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        payload = self.to_dict()
        validate_common(payload, name="NormalizedAssuranceRuntimeResult")
        for field in ("scene_id", "incident_id", "trace_id", "run_id"):
            require_text(payload[field], f"NormalizedAssuranceRuntimeResult.{field}")
        if payload["state_snapshot"] is not None:
            canonical_json(require_dict(payload["state_snapshot"], "state_snapshot"))
        for field in (
            "selected_plan",
            "escp_verification",
            "safety_verification",
            "final_gate_result",
            "source_artifacts",
        ):
            canonical_json(require_dict(payload[field], field))
        for field in (
            "plan_steps",
            "action_catalog",
            "action_supports",
            "action_preconditions",
            "action_ordering",
            "hitl_requirements",
            "hitl_receipts",
        ):
            values = require_list(payload[field], field)
            for item in values:
                canonical_json(require_dict(item, f"{field}[]"))
        for field in (
            "completed_step_ids",
            "mandatory_actions",
            "forbidden_actions",
            "blocked_actions",
            "normalization_warnings",
            "normalization_errors",
        ):
            _text_list(payload[field], field)
        _category_list(
            payload["expected_dependency_categories"], "expected_dependency_categories"
        )
        for field in ("resource_bundle_version", "policy_bundle_version"):
            if payload[field] is not None:
                require_text(payload[field], field)
        for key, value in payload["verifier_versions"].items():
            require_text(key, "verifier_versions key")
            require_text(value, "verifier_versions value")
        require_enum(
            payload["normalization_status"],
            "normalization_status",
            NORMALIZATION_STATUSES,
        )
        require_utc(payload["created_at"], "created_at")
        require_utc(payload["updated_at"], "updated_at")
        if payload["real_world_execution_allowed"] is not False:
            raise ContractValidationError(
                "normalized result cannot authorize execution"
            )
        if payload["schema_version"] != NORMALIZED_RUNTIME_SCHEMA_VERSION:
            raise ContractValidationError("unsupported normalized runtime schema")


@dataclass(frozen=True, slots=True)
class DependencyCompilationReport(StrictContractMixin):
    plan_version_id: str
    status: str
    expected_dependency_categories: list[str]
    compiled_dependency_categories: list[str]
    missing_dependency_categories: list[str]
    critical_missing_dependencies: list[str]
    warnings: list[str]
    errors: list[str]
    report_hash: str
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
        validate_common(payload, name="DependencyCompilationReport")
        require_text(payload["plan_version_id"], "plan_version_id")
        require_enum(payload["status"], "status", DEPENDENCY_COMPILATION_STATUSES)
        for field in (
            "expected_dependency_categories",
            "compiled_dependency_categories",
            "missing_dependency_categories",
            "critical_missing_dependencies",
            "warnings",
            "errors",
        ):
            _text_list(payload[field], field)
        expected = stable_record_hash(
            payload,
            exclude=("report_hash", "created_at", "updated_at"),
        )
        if payload["report_hash"] != expected:
            raise ContractValidationError(
                "DependencyCompilationReport.report_hash mismatch"
            )
        if payload["schema_version"] != DEPENDENCY_COMPILATION_REPORT_SCHEMA_VERSION:
            raise ContractValidationError("unsupported dependency report schema")


__all__ = [
    "DEPENDENCY_CATEGORY_NAMES",
    "DEPENDENCY_COMPILATION_REPORT_SCHEMA_VERSION",
    "DEPENDENCY_COMPILATION_STATUSES",
    "NORMALIZATION_STATUSES",
    "NORMALIZED_RUNTIME_SCHEMA_VERSION",
    "DependencyCompilationReport",
    "NormalizedAssuranceRuntimeResult",
]
