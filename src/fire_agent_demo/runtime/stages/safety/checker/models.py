"""Strongly typed, serialization-stable Deterministic Safety Assurance models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class StringEnum(str, Enum):
    def __str__(self) -> str:
        return self.value


class SafetyDecisionStatus(StringEnum):
    APPROVED = "approved"
    APPROVED_WITH_CONFIRMATION = "approved_with_confirmation"
    REVISION_REQUIRED = "revision_required"
    BLOCKED = "blocked"
    UNAVAILABLE_FAIL_CLOSED = "unavailable_fail_closed"


class FailureEffect(StringEnum):
    WARNING = "warning"
    CONFIRMATION_REQUIRED = "confirmation_required"
    REVISION_REQUIRED = "revision_required"
    HARD_BLOCK = "hard_block"
    FAIL_CLOSED = "fail_closed"


class SupportStatus(StringEnum):
    VERIFIED = "verified"
    PARTIAL = "partial"
    UNSUPPORTED = "unsupported"
    CONTRADICTED = "contradicted"
    MISSING = "missing"
    STALE = "stale"


class FreshnessStatus(StringEnum):
    FRESH = "fresh"
    AGING = "aging"
    STALE = "stale"
    EXPIRED = "expired"
    UNKNOWN = "unknown"


class ConflictStatus(StringEnum):
    RESOLVED = "resolved"
    UNRESOLVED = "unresolved"
    CRITICAL_UNRESOLVED = "critical_unresolved"
    NOT_APPLICABLE = "not_applicable"


class RepairType(StringEnum):
    REMOVE_ACTION = "remove_action"
    REPLACE_ACTION_FROM_CATALOG = "replace_action_from_catalog"
    REORDER_PLAN = "reorder_plan"
    REFRESH_STATE = "refresh_state"
    RETRIEVE_EVIDENCE = "retrieve_evidence"
    RESOLVE_CONFLICT = "resolve_conflict"
    ADD_CONFIRMATION_REQUIREMENT = "add_confirmation_requirement"
    REBIND_SUPPORT = "rebind_support"


class ObligationType(StringEnum):
    AUTHORITY = "authority"
    CATALOG = "catalog"
    MANDATORY_CONTROL = "mandatory_control"
    RISK_CONFIDENCE = "risk_confidence"
    PROOF = "proof"
    EVIDENCE = "evidence"
    TEMPORAL = "temporal"
    PRECONDITION = "precondition"
    DEPENDENCY = "dependency"
    CONFLICT = "conflict"
    CONFIRMATION = "confirmation"


def _enum_values(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _enum_values(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_enum_values(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class SafetyObligation:
    obligation_id: str
    obligation_type: ObligationType
    scope: str
    severity: str
    policy_id: str
    required: bool = True
    evidence_requirement: str | None = None
    state_requirement: str | None = None
    freshness_requirement: str | None = None
    confirmation_requirement: str | None = None
    failure_effect: FailureEffect = FailureEffect.FAIL_CLOSED

    def to_dict(self) -> dict[str, Any]:
        return _enum_values(asdict(self))


@dataclass(frozen=True, slots=True)
class ObligationResult:
    obligation: SafetyObligation
    satisfied: bool
    reason_code: str
    detail: str = ""
    action_id: str | None = None
    rule_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    state_ids: tuple[str, ...] = ()
    confirmation_ids: tuple[str, ...] = ()
    freshness_status: FreshnessStatus | None = None
    conflict_status: ConflictStatus | None = None
    failed_preconditions: tuple[str, ...] = ()
    repair_type: RepairType | None = None

    @property
    def effective_failure_effect(self) -> FailureEffect | None:
        return None if self.satisfied else self.obligation.failure_effect

    def to_dict(self) -> dict[str, Any]:
        value = _enum_values(asdict(self))
        value["obligation"] = self.obligation.to_dict()
        return value


@dataclass(frozen=True, slots=True)
class ActionSafetyDecision:
    action_id: str
    decision: SafetyDecisionStatus
    severity: str
    hard_blocked: bool
    requires_confirmation: bool
    requires_revision: bool
    policy_ids: tuple[str, ...]
    obligation_ids: tuple[str, ...]
    satisfied_obligations: tuple[str, ...]
    failed_obligations: tuple[str, ...]
    support_status: SupportStatus
    supporting_rule_ids: tuple[str, ...]
    supporting_evidence_ids: tuple[str, ...]
    supporting_state_ids: tuple[str, ...]
    freshness_status: FreshnessStatus
    conflict_status: ConflictStatus
    failed_preconditions: tuple[str, ...]
    required_confirmation_ids: tuple[str, ...]
    repair_request_ids: tuple[str, ...]
    rationale_code: str
    real_world_execution_allowed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return _enum_values(asdict(self))


@dataclass(frozen=True, slots=True)
class RepairRequest:
    repair_request_id: str
    action_id: str
    failed_obligation_ids: tuple[str, ...]
    repair_type: RepairType
    required_change: str
    prohibited_change: str
    required_evidence_ids: tuple[str, ...]
    required_state_refresh_ids: tuple[str, ...]
    required_confirmation_ids: tuple[str, ...]
    retry_budget_remaining: int
    target_stage: str
    reason_code: str

    def to_dict(self) -> dict[str, Any]:
        return _enum_values(asdict(self))


@dataclass(frozen=True, slots=True)
class PolicyDefinition:
    policy_id: str
    policy_version: str
    description: str
    source_type: str
    applicable_action_types: tuple[str, ...]
    failure_effect: FailureEffect
    severity: str
    enabled: bool = True
    thresholds: dict[str, float] = field(default_factory=dict)
    ttl_seconds: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PolicyBundle:
    schema_version: str
    bundle_id: str
    policy_version: str
    generated_at_policy: str
    max_payload_bytes: int
    settings: dict[str, Any]
    policies: tuple[PolicyDefinition, ...]
    sha256: str
    source_path: str

    @property
    def by_id(self) -> dict[str, PolicyDefinition]:
        return {policy.policy_id: policy for policy in self.policies if policy.enabled}


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    issue_id: str
    reason_code: str
    detail: str
    failure_effect: FailureEffect
    policy_id: str
    obligation_type: ObligationType = ObligationType.AUTHORITY
    action_id: str | None = None
    severity: str = "critical"


@dataclass(frozen=True, slots=True)
class ValidatedSafetyInput:
    agent_brain: dict[str, Any]
    escp: dict[str, Any]
    selected_plan: dict[str, Any]
    selected_actions: tuple[dict[str, Any], ...]
    action_catalog: tuple[dict[str, Any], ...]
    proofs: tuple[dict[str, Any], ...]
    evidence_registry: dict[str, Any]
    risk_assessment: dict[str, Any]
    decision_envelope: dict[str, Any]
    blocked_actions: tuple[dict[str, Any], ...]
    confirmations: tuple[dict[str, Any], ...]
    evaluation_time: str | None
    source_input: dict[str, Any]


@dataclass(frozen=True, slots=True)
class InputValidationResult:
    value: ValidatedSafetyInput | None
    issues: tuple[ValidationIssue, ...]

    @property
    def valid(self) -> bool:
        return self.value is not None and not self.issues


@dataclass(frozen=True, slots=True)
class SafetyAssuranceCertificate:
    certificate_schema_version: str
    certificate_id: str
    policy_bundle_id: str
    policy_bundle_sha256: str
    input_sha256: str
    escp_result_sha256: str
    evidence_registry_sha256: str
    risk_assessment_sha256: str
    decision_sha256: str
    evaluated_action_ids: tuple[str, ...]
    satisfied_obligation_ids: tuple[str, ...]
    failed_obligation_ids: tuple[str, ...]
    hard_block_policy_ids: tuple[str, ...]
    required_confirmation_ids: tuple[str, ...]
    repair_request_ids: tuple[str, ...]
    deterministic: bool
    real_world_execution_allowed: bool
    generated_at_policy: str
    audit_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return _enum_values(asdict(self))


__all__ = [
    "ActionSafetyDecision",
    "ConflictStatus",
    "FailureEffect",
    "FreshnessStatus",
    "InputValidationResult",
    "ObligationResult",
    "ObligationType",
    "PolicyBundle",
    "PolicyDefinition",
    "RepairRequest",
    "RepairType",
    "SafetyAssuranceCertificate",
    "SafetyDecisionStatus",
    "SafetyObligation",
    "SupportStatus",
    "ValidatedSafetyInput",
    "ValidationIssue",
]
