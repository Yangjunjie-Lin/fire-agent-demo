"""Frozen public Contract for the canonical A-CHAM transition entry point."""

from __future__ import annotations

from dataclasses import asdict, dataclass, is_dataclass
from enum import Enum
from typing import Any

from ..contracts import AssuranceCertificate, CertificateDependency, PlanDependency, PlanVersion
from ..contracts.common import stable_hash
from ..dependency.contracts import DependencyCompletenessReport
from ..graph import ACTAHGraph


class _ValueEnum(str, Enum):
    def __str__(self) -> str:
        return self.value


class AssuranceAuthority(_ValueEnum):
    SOURCE = "SOURCE"
    ESCP = "ESCP"
    SAFETY = "SAFETY"
    HITL = "HITL"
    FINAL_GATE = "FINAL_GATE"


class CertificateLifecycleStatus(_ValueEnum):
    ACTIVE = "ACTIVE"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"
    SUPERSEDED = "SUPERSEDED"
    REVERIFICATION_REQUIRED = "REVERIFICATION_REQUIRED"
    HITL_PENDING = "HITL_PENDING"


class RepairAcceptanceStatus(_ValueEnum):
    CANDIDATE = "CANDIDATE"
    FEASIBLE = "FEASIBLE"
    VERIFIED = "VERIFIED"
    HITL_PENDING = "HITL_PENDING"
    FINAL_GATE_REJECTED = "FINAL_GATE_REJECTED"
    ACCEPTED = "ACCEPTED"


class TransitionStatus(_ValueEnum):
    COMPLETED = "COMPLETED"
    SAFE_BLOCKED = "SAFE_BLOCKED"
    FAILED_CLOSED = "FAILED_CLOSED"


@dataclass(frozen=True, slots=True)
class TransitionTraceEntry:
    sequence: int
    stage: str
    outcome: str
    reason_codes: tuple[str, ...]
    details: dict[str, Any]
    observed_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class AChamRuntimeContext:
    """Structured X_t input; no field permits free-form LLM decisions."""

    at_time: str
    dependencies: tuple[PlanDependency, ...]
    certificate_dependencies: tuple[CertificateDependency, ...]
    completeness_report: DependencyCompletenessReport
    state_snapshot: Any | None
    dependency_compilation_hash: str
    action_catalog: tuple[dict[str, Any], ...]
    rules: tuple[dict[str, Any], ...] = ()
    evidence: tuple[dict[str, Any], ...] = ()
    confirmations: tuple[dict[str, Any], ...] = ()
    resources: tuple[dict[str, Any], ...] = ()
    mandatory_action_ids: tuple[str, ...] = ()
    forbidden_action_ids: tuple[str, ...] = ()
    blocked_action_ids: tuple[str, ...] = ()
    declared_alternatives: tuple[Any, ...] = ()
    hard_invariant_context: Any | None = None
    repair_verification_context: Any | None = None
    old_assurance_bundle: Any | None = None
    reverification_authority: Any | None = None
    snapshot_compatibility: dict[str, Any] | None = None
    confirmation_context: dict[str, Any] | None = None
    real_world_execution_allowed: bool = False
    allow_persist: bool = False

    def __post_init__(self) -> None:
        if self.real_world_execution_allowed is not False:
            raise ValueError("A-CHAM cannot authorize real-world execution")
        if self.allow_persist is not False:
            raise ValueError("method reproduction cannot persist runtime state")
        if not self.at_time:
            raise ValueError("A-CHAM requires an explicit deterministic at_time")


def _value(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if is_dataclass(value):
        return _value(asdict(value))
    if isinstance(value, tuple):
        return [_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _value(item) for key, item in value.items()}
    return value


def _strip_runtime_measurements(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _strip_runtime_measurements(item)
            for key, item in value.items()
            if key not in {"latency_ms", "duration_ms", "elapsed_ms"}
        }
    if isinstance(value, list):
        return [_strip_runtime_measurements(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class AChamTransitionResult:
    transition_id: str
    status: str
    selected_mode: str
    plan_version_before: PlanVersion
    plan_version_after: PlanVersion | None
    graph_before: ACTAHGraph
    graph_after: ACTAHGraph
    certificates_before: tuple[AssuranceCertificate, ...]
    certificates_after: tuple[AssuranceCertificate, ...]
    certificate_statuses: dict[str, str]
    invalidation_result: Any | None
    mode_analysis: Any | None
    marp_execution: Any | None
    reverification_outcome: Any | None
    repair_acceptance_status: str | None
    release_eligible: bool
    current_plan_pointer_updated: bool
    new_certificate_ids: tuple[str, ...]
    revoked_certificate_ids: tuple[str, ...]
    proof_fragments_reused: tuple[str, ...]
    proof_fragments_reverified: tuple[str, ...]
    invariant_checks: tuple[dict[str, Any], ...]
    failure_stage: str | None
    failure_reasons: tuple[str, ...]
    trace: tuple[TransitionTraceEntry, ...]
    result_hash: str
    real_world_execution_allowed: bool = False
    allow_persist: bool = False
    schema_version: str = "a-cham-transition-v1"

    def __post_init__(self) -> None:
        TransitionStatus(self.status)
        if self.real_world_execution_allowed is not False or self.allow_persist is not False:
            raise ValueError("A-CHAM transition authority boundary violated")
        if self.release_eligible and self.plan_version_after is None:
            raise ValueError("release-eligible transition requires a current plan")
        expected = stable_hash(self.semantic_dict())
        if self.result_hash and self.result_hash != expected:
            raise ValueError("A-CHAM transition result hash mismatch")

    def semantic_dict(self) -> dict[str, Any]:
        payload = self.to_dict()
        payload.pop("result_hash")
        return _strip_runtime_measurements(payload)

    def to_dict(self) -> dict[str, Any]:
        return {
            "transition_id": self.transition_id,
            "status": self.status,
            "selected_mode": self.selected_mode,
            "plan_version_before": _value(self.plan_version_before),
            "plan_version_after": _value(self.plan_version_after),
            "graph_before": _value(self.graph_before),
            "graph_after": _value(self.graph_after),
            "certificates_before": _value(self.certificates_before),
            "certificates_after": _value(self.certificates_after),
            "certificate_statuses": dict(sorted(self.certificate_statuses.items())),
            "invalidation_result": _value(self.invalidation_result),
            "mode_analysis": _value(self.mode_analysis),
            "marp_execution": _value(self.marp_execution),
            "reverification_outcome": _value(self.reverification_outcome),
            "repair_acceptance_status": self.repair_acceptance_status,
            "release_eligible": self.release_eligible,
            "current_plan_pointer_updated": self.current_plan_pointer_updated,
            "new_certificate_ids": list(self.new_certificate_ids),
            "revoked_certificate_ids": list(self.revoked_certificate_ids),
            "proof_fragments_reused": list(self.proof_fragments_reused),
            "proof_fragments_reverified": list(self.proof_fragments_reverified),
            "invariant_checks": _value(self.invariant_checks),
            "failure_stage": self.failure_stage,
            "failure_reasons": list(self.failure_reasons),
            "trace": [item.to_dict() for item in self.trace],
            "result_hash": self.result_hash,
            "real_world_execution_allowed": self.real_world_execution_allowed,
            "allow_persist": self.allow_persist,
            "schema_version": self.schema_version,
        }


__all__ = [
    "AChamRuntimeContext",
    "AChamTransitionResult",
    "AssuranceAuthority",
    "CertificateLifecycleStatus",
    "RepairAcceptanceStatus",
    "TransitionStatus",
    "TransitionTraceEntry",
]
