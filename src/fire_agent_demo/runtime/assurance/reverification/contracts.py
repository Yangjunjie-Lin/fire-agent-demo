"""Immutable Contracts for Prompt 9 selective re-verification."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

from ..contracts import (
    AssuranceCertificate,
    CertificateDependency,
    PlanDependency,
    PlanVersion,
)
from ..contracts.common import (
    ContractValidationError,
    canonical_json,
    json_value,
    require_text,
    require_utc,
    stable_hash,
)
from ..graph import ACTAHGraph
from .enums import ReuseDecision, ReuseType


SEMANTIC_DIFF_SCHEMA_VERSION = "a-cham-assurance-semantic-diff-v1"
CLOSURE_SCHEMA_VERSION = "a-cham-verification-dependency-closure-v1"
SCOPE_SCHEMA_VERSION = "a-cham-reverification-scope-v1"
REUSE_DECISION_SCHEMA_VERSION = "a-cham-certificate-reuse-decision-v1"
CACHE_KEY_SCHEMA_VERSION = "a-cham-semantic-cache-key-v1"
INCREMENTAL_RESULT_SCHEMA_VERSION = "a-cham-incremental-verification-result-v1"
FULL_RESULT_SCHEMA_VERSION = "a-cham-full-verification-result-v1"
EQUIVALENCE_SCHEMA_VERSION = "a-cham-incremental-full-equivalence-v1"
RUN_SCHEMA_VERSION = "a-cham-reverification-run-v1"


def _text_tuple(value: tuple[str, ...], field: str) -> None:
    if len(value) != len(set(value)):
        raise ContractValidationError(f"{field} must contain unique values")
    for item in value:
        require_text(item, field)


def _pair_tuple(value: tuple[tuple[str, str], ...], field: str) -> None:
    if len(value) != len(set(value)):
        raise ContractValidationError(f"{field} must contain unique pairs")
    for pair in value:
        if len(pair) != 2:
            raise ContractValidationError(f"{field} must contain ID pairs")
        require_text(pair[0], field)
        require_text(pair[1], field)


def _semantic_hash(payload: Mapping[str, Any], field: str) -> str:
    return stable_hash({key: value for key, value in payload.items() if key != field})


@dataclass(frozen=True, slots=True)
class AssuranceBundle:
    """One immutable assurance snapshot supplied by existing authorities."""

    plan_version: PlanVersion
    graph: ACTAHGraph
    dependencies: tuple[PlanDependency, ...]
    certificates: tuple[AssuranceCertificate, ...]
    certificate_dependencies: tuple[CertificateDependency, ...]
    dependency_completeness_assumption_satisfied: bool
    dependency_compilation_hash: str
    snapshot_id: str | None
    snapshot_compatibility: dict[str, Any]
    policy_bundle_version: str
    resource_bundle_hash: str
    verifier_versions: dict[str, str]
    action_catalog_version: str
    confirmation_context: dict[str, Any]
    action_verdicts: dict[str, str]
    obligation_verdicts: dict[str, str]
    escp_status: str
    safety_status: str
    hitl_status: str
    final_gate_status: str
    release_eligibility: bool
    created_at: str
    state_snapshot: Any | None = None

    def __post_init__(self) -> None:
        if self.graph.plan_version_id != self.plan_version.plan_version_id:
            raise ContractValidationError("bundle graph/PlanVersion mismatch")
        if self.graph.snapshot_id != self.snapshot_id:
            raise ContractValidationError("bundle graph/snapshot mismatch")
        if any(
            item.plan_version_id != self.plan_version.plan_version_id
            for item in self.dependencies
        ):
            raise ContractValidationError("bundle dependency/PlanVersion mismatch")
        if any(
            item.plan_version_id != self.plan_version.plan_version_id
            for item in self.certificates
        ):
            raise ContractValidationError("bundle certificate/PlanVersion mismatch")
        dependency_ids = {item.dependency_id for item in self.dependencies}
        certificate_ids = {item.certificate_id for item in self.certificates}
        if any(
            item.dependency_id not in dependency_ids
            or item.certificate_id not in certificate_ids
            for item in self.certificate_dependencies
        ):
            raise ContractValidationError("bundle certificate dependency is orphaned")
        for field in (
            "dependency_compilation_hash",
            "policy_bundle_version",
            "resource_bundle_hash",
            "action_catalog_version",
            "escp_status",
            "safety_status",
            "hitl_status",
            "final_gate_status",
        ):
            require_text(getattr(self, field), f"AssuranceBundle.{field}")
        require_utc(self.created_at, "AssuranceBundle.created_at")
        canonical_json(self.verifier_versions)
        canonical_json(self.snapshot_compatibility)
        canonical_json(self.confirmation_context)
        canonical_json(self.action_verdicts)
        canonical_json(self.obligation_verdicts)

    @property
    def bundle_hash(self) -> str:
        return stable_hash(
            {
                "plan_hash": self.plan_version.plan_hash,
                "graph_fingerprint": self.graph.fingerprint(),
                "dependency_hashes": sorted(
                    item.dependency_hash() for item in self.dependencies
                ),
                "certificate_hashes": sorted(
                    item.certificate_hash for item in self.certificates
                ),
                "dependency_compilation_hash": self.dependency_compilation_hash,
                "snapshot_id": self.snapshot_id,
                "snapshot_compatibility": self.snapshot_compatibility,
                "policy_bundle_version": self.policy_bundle_version,
                "resource_bundle_hash": self.resource_bundle_hash,
                "verifier_versions": self.verifier_versions,
                "action_catalog_version": self.action_catalog_version,
                "confirmation_context": self.confirmation_context,
                "action_verdicts": self.action_verdicts,
                "obligation_verdicts": self.obligation_verdicts,
                "escp_status": self.escp_status,
                "safety_status": self.safety_status,
                "hitl_status": self.hitl_status,
                "final_gate_status": self.final_gate_status,
                "release_eligibility": self.release_eligibility,
            }
        )


@dataclass(frozen=True, slots=True)
class AssuranceSemanticDiff:
    diff_id: str
    old_plan_version_id: str
    new_plan_version_id: str
    old_graph_fingerprint: str
    new_graph_fingerprint: str
    old_snapshot_id: str | None
    new_snapshot_id: str | None
    unchanged_step_pairs: tuple[tuple[str, str], ...]
    modified_step_pairs: tuple[tuple[str, str], ...]
    reordered_step_pairs: tuple[tuple[str, str], ...]
    added_step_ids: tuple[str, ...]
    removed_step_ids: tuple[str, ...]
    unchanged_dependency_pairs: tuple[tuple[str, str], ...]
    modified_dependency_pairs: tuple[tuple[str, str], ...]
    added_dependency_ids: tuple[str, ...]
    removed_dependency_ids: tuple[str, ...]
    status_changed_dependency_ids: tuple[str, ...]
    version_changed_dependency_ids: tuple[str, ...]
    temporal_changed_dependency_ids: tuple[str, ...]
    unchanged_obligations: tuple[str, ...]
    changed_obligations: tuple[str, ...]
    unchanged_resources: tuple[str, ...]
    changed_resources: tuple[str, ...]
    unchanged_confirmations: tuple[str, ...]
    changed_confirmations: tuple[str, ...]
    unchanged_certificate_candidates: tuple[str, ...]
    invalidated_certificate_ids: tuple[str, ...]
    unchanged_objects: tuple[str, ...]
    structurally_changed_objects: tuple[str, ...]
    semantically_changed_objects: tuple[str, ...]
    new_objects: tuple[str, ...]
    removed_objects: tuple[str, ...]
    invalidated_objects: tuple[str, ...]
    unknown_change_objects: tuple[str, ...]
    context_changes: tuple[str, ...]
    diff_complete: bool
    semantic_diff_hash: str
    created_at: str
    schema_version: str = SEMANTIC_DIFF_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field in (
            "diff_id",
            "old_plan_version_id",
            "new_plan_version_id",
            "old_graph_fingerprint",
            "new_graph_fingerprint",
            "semantic_diff_hash",
        ):
            require_text(getattr(self, field), field)
        for field in (
            "unchanged_step_pairs",
            "modified_step_pairs",
            "reordered_step_pairs",
            "unchanged_dependency_pairs",
            "modified_dependency_pairs",
        ):
            object.__setattr__(
                self,
                field,
                tuple(tuple(pair) for pair in getattr(self, field)),
            )
            _pair_tuple(getattr(self, field), field)
        for field, value in asdict(self).items():
            if isinstance(value, tuple) and field not in {
                "unchanged_step_pairs",
                "modified_step_pairs",
                "reordered_step_pairs",
                "unchanged_dependency_pairs",
                "modified_dependency_pairs",
            }:
                _text_tuple(getattr(self, field), field)
            elif isinstance(value, list):
                object.__setattr__(self, field, tuple(value))
        require_utc(self.created_at, "created_at")
        if self.schema_version != SEMANTIC_DIFF_SCHEMA_VERSION:
            raise ContractValidationError("unsupported semantic diff schema")
        if self.semantic_diff_hash != _semantic_hash(
            self.to_dict(), "semantic_diff_hash"
        ):
            raise ContractValidationError("semantic_diff_hash mismatch")

    def to_dict(self) -> dict[str, Any]:
        return json_value(asdict(self))


@dataclass(frozen=True, slots=True)
class VerificationDependencyClosure:
    directly_changed_objects: tuple[str, ...]
    transitively_affected_objects: tuple[str, ...]
    affected_action_ids: tuple[str, ...]
    affected_plan_step_ids: tuple[str, ...]
    affected_obligation_ids: tuple[str, ...]
    affected_certificate_ids: tuple[str, ...]
    affected_release_obligations: tuple[str, ...]
    unaffected_closed_components: tuple[tuple[str, ...], ...]
    unknown_scope_objects: tuple[str, ...]
    closure_complete: bool
    reason_codes: tuple[str, ...]
    closure_hash: str
    schema_version: str = CLOSURE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field in (
            "directly_changed_objects",
            "transitively_affected_objects",
            "affected_action_ids",
            "affected_plan_step_ids",
            "affected_obligation_ids",
            "affected_certificate_ids",
            "affected_release_obligations",
            "unknown_scope_objects",
            "reason_codes",
        ):
            _text_tuple(getattr(self, field), field)
        for component in self.unaffected_closed_components:
            _text_tuple(component, "unaffected_closed_components[]")
        if self.schema_version != CLOSURE_SCHEMA_VERSION:
            raise ContractValidationError("unsupported closure schema")
        if self.closure_hash != _semantic_hash(self.to_dict(), "closure_hash"):
            raise ContractValidationError("closure_hash mismatch")

    def to_dict(self) -> dict[str, Any]:
        return json_value(asdict(self))


@dataclass(frozen=True, slots=True)
class ReverificationScope:
    scope_id: str
    old_plan_version_id: str
    new_plan_version_id: str
    reuse_eligible_action_ids: tuple[str, ...]
    reverify_action_ids: tuple[str, ...]
    full_reverify_action_ids: tuple[str, ...]
    reuse_eligible_step_ids: tuple[str, ...]
    reverify_step_ids: tuple[str, ...]
    reuse_eligible_obligation_ids: tuple[str, ...]
    reverify_obligation_ids: tuple[str, ...]
    preserve_certificate_ids: tuple[str, ...]
    reuse_proof_from_certificate_ids: tuple[str, ...]
    revoke_or_reject_certificate_ids: tuple[str, ...]
    reverify_escp: bool
    reverify_safety: bool
    reverify_hitl: bool
    reverify_final_gate: bool
    dependency_completeness_assumption_satisfied: bool
    scope_complete: bool
    full_fallback_required: bool
    reason_codes: tuple[str, ...]
    scope_hash: str
    schema_version: str = SCOPE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field in (
            "scope_id",
            "old_plan_version_id",
            "new_plan_version_id",
            "scope_hash",
        ):
            require_text(getattr(self, field), field)
        for field, value in asdict(self).items():
            if isinstance(value, tuple):
                _text_tuple(getattr(self, field), field)
        action_sets = (
            set(self.reuse_eligible_action_ids),
            set(self.reverify_action_ids),
            set(self.full_reverify_action_ids),
        )
        if any(
            action_sets[i] & action_sets[j] for i in range(3) for j in range(i + 1, 3)
        ):
            raise ContractValidationError("action scope classes must be disjoint")
        if self.full_fallback_required and self.scope_complete:
            raise ContractValidationError(
                "full fallback cannot be a complete selective scope"
            )
        if self.schema_version != SCOPE_SCHEMA_VERSION:
            raise ContractValidationError("unsupported scope schema")
        if self.scope_hash != _semantic_hash(self.to_dict(), "scope_hash"):
            raise ContractValidationError("scope_hash mismatch")

    def to_dict(self) -> dict[str, Any]:
        return json_value(asdict(self))


@dataclass(frozen=True, slots=True)
class ReuseConditionCheck:
    condition_id: str
    passed: bool
    reason_code: str

    def __post_init__(self) -> None:
        require_text(self.condition_id, "condition_id")
        require_text(self.reason_code, "reason_code")

    def to_dict(self) -> dict[str, Any]:
        return json_value(asdict(self))


@dataclass(frozen=True, slots=True)
class CertificateReuseDecision:
    decision_id: str
    source_certificate_id: str
    source_plan_version_id: str
    target_plan_version_id: str
    target_action_id: str | None
    decision: ReuseDecision
    reuse_type: ReuseType
    source_dependency_hash: str
    target_dependency_hash: str
    source_context_hash: str
    target_context_hash: str
    checked_conditions: tuple[ReuseConditionCheck, ...]
    failed_conditions: tuple[str, ...]
    reason_codes: tuple[str, ...]
    decision_hash: str
    created_at: str
    schema_version: str = REUSE_DECISION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if not isinstance(self.decision, ReuseDecision):
            object.__setattr__(self, "decision", ReuseDecision(self.decision))
        if not isinstance(self.reuse_type, ReuseType):
            object.__setattr__(self, "reuse_type", ReuseType(self.reuse_type))
        for field in (
            "decision_id",
            "source_certificate_id",
            "source_plan_version_id",
            "target_plan_version_id",
            "source_dependency_hash",
            "target_dependency_hash",
            "source_context_hash",
            "target_context_hash",
            "decision_hash",
        ):
            require_text(getattr(self, field), field)
        _text_tuple(self.failed_conditions, "failed_conditions")
        _text_tuple(self.reason_codes, "reason_codes")
        require_utc(self.created_at, "created_at")
        if self.schema_version != REUSE_DECISION_SCHEMA_VERSION:
            raise ContractValidationError("unsupported reuse decision schema")
        if self.decision_hash != _semantic_hash(self.to_dict(), "decision_hash"):
            raise ContractValidationError("decision_hash mismatch")

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["decision"] = self.decision.value
        payload["reuse_type"] = self.reuse_type.value
        payload["checked_conditions"] = [
            item.to_dict() for item in self.checked_conditions
        ]
        return json_value(payload)


@dataclass(frozen=True, slots=True)
class VerificationCacheKey:
    verification_target_type: str
    semantic_fingerprint: str
    dependency_closure_hash: str
    snapshot_compatibility_hash: str
    verifier_name: str
    verifier_version: str
    policy_bundle_version: str
    resource_bundle_hash: str
    action_catalog_version: str
    confirmation_context_hash: str
    plan_ordering_context_hash: str
    cache_key_hash: str
    schema_version: str = CACHE_KEY_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field in self.__dataclass_fields__:
            require_text(getattr(self, field), field)
        if self.schema_version != CACHE_KEY_SCHEMA_VERSION:
            raise ContractValidationError("unsupported cache key schema")
        if self.cache_key_hash != _semantic_hash(self.to_dict(), "cache_key_hash"):
            raise ContractValidationError("cache_key_hash mismatch")

    def to_dict(self) -> dict[str, Any]:
        return json_value(asdict(self))


@dataclass(frozen=True, slots=True)
class CacheLookupResult:
    cache_key_hash: str
    cache_entry_id: str | None
    raw_cache_hit: bool
    accepted_cache_hit: bool
    rejected_cache_hit: bool
    cache_miss: bool
    state: str
    rejection_reason: str | None

    def to_dict(self) -> dict[str, Any]:
        return json_value(asdict(self))


@dataclass(frozen=True, slots=True)
class AuthorityVerificationResult:
    action_verdicts: dict[str, str]
    obligation_verdicts: dict[str, str]
    dependency_verdicts: dict[str, str]
    escp_status: str
    safety_status: str
    hitl_status: str
    final_gate_status: str
    release_eligibility: bool
    certificate_validity: dict[str, str]
    verifier_calls: int
    escp_calls: int
    safety_calls: int
    latency_ms: float

    def __post_init__(self) -> None:
        canonical_json(self.action_verdicts)
        canonical_json(self.obligation_verdicts)
        canonical_json(self.dependency_verdicts)
        canonical_json(self.certificate_validity)
        for field in (
            "escp_status",
            "safety_status",
            "hitl_status",
            "final_gate_status",
        ):
            require_text(getattr(self, field), field)
        if min(self.verifier_calls, self.escp_calls, self.safety_calls) < 0:
            raise ContractValidationError("authority call counts must be non-negative")

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("latency_ms")
        return json_value(payload)

    def to_dict(self) -> dict[str, Any]:
        return json_value(asdict(self))


@dataclass(frozen=True, slots=True)
class IncrementalVerificationResult:
    run_id: str
    old_plan_version_id: str
    new_plan_version_id: str
    semantic_diff_id: str
    scope_id: str
    preserved_certificate_ids: tuple[str, ...]
    reused_source_certificate_ids: tuple[str, ...]
    new_certificate_ids: tuple[str, ...]
    rejected_reuse_decision_ids: tuple[str, ...]
    cache_hits: int
    cache_misses: int
    cache_rejections: int
    reverified_dependency_ids: tuple[str, ...]
    reverified_action_ids: tuple[str, ...]
    reverified_step_ids: tuple[str, ...]
    full_reverified_components: tuple[str, ...]
    action_verdicts: dict[str, str]
    obligation_verdicts: dict[str, str]
    dependency_verdicts: dict[str, str]
    certificate_validity: dict[str, str]
    escp_status: str
    safety_status: str
    hitl_status: str
    final_gate_status: str
    release_eligibility: bool
    dependency_completeness_assumption_satisfied: bool
    full_fallback_used: bool
    verification_scope_ratio: float
    certificate_reuse_ratio: float
    verifier_calls: int
    escp_calls: int
    safety_calls: int
    latency_ms: float
    incremental_verdict: str
    result_hash: str
    warnings: tuple[str, ...]
    errors: tuple[str, ...]
    schema_version: str = INCREMENTAL_RESULT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field in (
            "run_id",
            "old_plan_version_id",
            "new_plan_version_id",
            "semantic_diff_id",
            "scope_id",
            "incremental_verdict",
            "result_hash",
        ):
            require_text(getattr(self, field), field)
        for field, value in asdict(self).items():
            if isinstance(value, tuple):
                _text_tuple(getattr(self, field), field)
        for value in (self.verification_scope_ratio, self.certificate_reuse_ratio):
            if not 0.0 <= value <= 1.0:
                raise ContractValidationError("verification ratios must be in [0,1]")
        if min(self.cache_hits, self.cache_misses, self.cache_rejections) < 0:
            raise ContractValidationError("cache counts must be non-negative")
        if self.release_eligibility and self.final_gate_status not in {
            "VERIFIED",
            "PASSED",
            "released",
            "released_with_disclosures",
        }:
            raise ContractValidationError("release requires a passing Final Gate")
        if self.schema_version != INCREMENTAL_RESULT_SCHEMA_VERSION:
            raise ContractValidationError("unsupported incremental result schema")
        if self.result_hash != _semantic_hash(self.semantic_dict(), "result_hash"):
            raise ContractValidationError("incremental result_hash mismatch")

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("latency_ms")
        return json_value(payload)

    def to_dict(self) -> dict[str, Any]:
        return json_value(asdict(self))


@dataclass(frozen=True, slots=True)
class FullVerificationResult:
    run_id: str
    plan_version_id: str
    action_verdicts: dict[str, str]
    obligation_verdicts: dict[str, str]
    dependency_verdicts: dict[str, str]
    certificate_validity: dict[str, str]
    escp_status: str
    safety_status: str
    hitl_status: str
    final_gate_status: str
    release_eligibility: bool
    verifier_calls: int
    escp_calls: int
    safety_calls: int
    latency_ms: float
    full_verdict: str
    result_hash: str
    schema_version: str = FULL_RESULT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field in ("run_id", "plan_version_id", "full_verdict", "result_hash"):
            require_text(getattr(self, field), field)
        if self.schema_version != FULL_RESULT_SCHEMA_VERSION:
            raise ContractValidationError("unsupported full result schema")
        if self.result_hash != _semantic_hash(self.semantic_dict(), "result_hash"):
            raise ContractValidationError("full result_hash mismatch")

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("latency_ms")
        return json_value(payload)

    def to_dict(self) -> dict[str, Any]:
        return json_value(asdict(self))


@dataclass(frozen=True, slots=True)
class EquivalenceResult:
    incremental_run_id: str
    full_run_id: str
    equivalent: bool
    critical_verdict_equivalent: bool
    action_verdict_mismatches: dict[str, dict[str, str | None]]
    obligation_mismatches: dict[str, dict[str, str | None]]
    dependency_mismatches: dict[str, dict[str, str | None]]
    safety_mismatch: bool
    hitl_mismatch: bool
    final_gate_mismatch: bool
    release_mismatch: bool
    certificate_mismatches: dict[str, dict[str, str | None]]
    incremental_more_conservative: bool
    unsafe_incremental_acceptance: bool
    reason_codes: tuple[str, ...]
    equivalence_hash: str
    schema_version: str = EQUIVALENCE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        require_text(self.incremental_run_id, "incremental_run_id")
        require_text(self.full_run_id, "full_run_id")
        _text_tuple(self.reason_codes, "reason_codes")
        if self.unsafe_incremental_acceptance and self.critical_verdict_equivalent:
            raise ContractValidationError("unsafe acceptance cannot be equivalent")
        if self.schema_version != EQUIVALENCE_SCHEMA_VERSION:
            raise ContractValidationError("unsupported equivalence schema")
        if self.equivalence_hash != _semantic_hash(self.to_dict(), "equivalence_hash"):
            raise ContractValidationError("equivalence_hash mismatch")

    def to_dict(self) -> dict[str, Any]:
        return json_value(asdict(self))


@dataclass(frozen=True, slots=True)
class ReverificationRunRecord:
    run_id: str
    old_plan_version_id: str
    new_plan_version_id: str
    semantic_diff_hash: str
    scope_hash: str
    graph_fingerprint_old: str
    graph_fingerprint_new: str
    dependency_hash_old: str
    dependency_hash_new: str
    cache_hits: int
    cache_misses: int
    cache_rejections: int
    preserved_certificate_ids: tuple[str, ...]
    source_certificate_ids: tuple[str, ...]
    new_certificate_ids: tuple[str, ...]
    reverified_object_ids: tuple[str, ...]
    full_fallback_used: bool
    incremental_verdict: str
    full_verdict: str
    equivalent: bool
    unsafe_acceptance: bool
    selector_version: str
    executor_version: str
    reuse_policy_version: str
    config_hash: str
    result_payload: dict[str, Any]
    created_at: str
    schema_version: str = RUN_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field in (
            "run_id",
            "old_plan_version_id",
            "new_plan_version_id",
            "semantic_diff_hash",
            "scope_hash",
            "graph_fingerprint_old",
            "graph_fingerprint_new",
            "dependency_hash_old",
            "dependency_hash_new",
            "incremental_verdict",
            "full_verdict",
            "selector_version",
            "executor_version",
            "reuse_policy_version",
            "config_hash",
        ):
            require_text(getattr(self, field), field)
        for field in (
            "preserved_certificate_ids",
            "source_certificate_ids",
            "new_certificate_ids",
            "reverified_object_ids",
        ):
            _text_tuple(getattr(self, field), field)
        canonical_json(self.result_payload)
        require_utc(self.created_at, "created_at")
        if self.schema_version != RUN_SCHEMA_VERSION:
            raise ContractValidationError("unsupported run schema")

    def to_dict(self) -> dict[str, Any]:
        return json_value(asdict(self))


__all__ = [
    "AssuranceBundle",
    "AssuranceSemanticDiff",
    "AuthorityVerificationResult",
    "CacheLookupResult",
    "CertificateReuseDecision",
    "EquivalenceResult",
    "FullVerificationResult",
    "IncrementalVerificationResult",
    "ReuseConditionCheck",
    "ReverificationRunRecord",
    "ReverificationScope",
    "VerificationCacheKey",
    "VerificationDependencyClosure",
]
