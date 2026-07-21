"""Immutable contracts for Minimum Assurance Restoration (Prompt 8).

The repair package is an offline candidate-producing layer.  It deliberately
contains no model client, database connection, approval authority or execution
handle.  Contracts are JSON-only so a problem can be replayed by both solvers.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

from ..contracts.common import (
    ContractValidationError,
    canonical_json,
    require_enum,
    require_text,
    require_utc,
    stable_hash,
)


MARP_SCHEMA_VERSION = "a-cham-marp-v1"
MARP_COST_SCHEMA_VERSION = "a-cham-marp-cost-config-v1"
MARP_SOLUTION_SCHEMA_VERSION = "a-cham-marp-solution-v1"
REPAIR_RESULT_SCHEMA_VERSION = "a-cham-assurance-repair-result-v1"

MODES = frozenset({"NO_OP", "LOCAL_REPAIR", "GLOBAL_REPLAN", "IMMEDIATE_SAFE_BLOCK"})
SCOPES = frozenset({"NO_OP", "LOCAL_REPAIR", "GLOBAL_REPLAN", "IMMEDIATE_SAFE_BLOCK"})
SOLUTION_STATUSES = frozenset(
    {
        "OPTIMAL",
        "FEASIBLE",
        "INFEASIBLE",
        "UNKNOWN",
        "INVALID_PROBLEM",
        "TIME_LIMIT",
        "BLOCK_ONLY",
        "NO_REPAIR_REQUIRED",
    }
)
REPAIR_STATUSES = frozenset(
    {
        "NO_REPAIR_REQUIRED",
        "BLOCK_ONLY",
        "REPAIR_FOUND_VERIFICATION_PENDING",
        "REPAIR_FOUND_HITL_PENDING",
        "REPAIR_ACCEPTED",
        "NO_FEASIBLE_REPAIR",
        "SOLVER_TIMEOUT",
        "INVALID_INPUT",
        "FAIL_CLOSED",
    }
)


def _text_tuple(value: Any, field: str, *, unique: bool = True) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise ContractValidationError(f"{field} must be a list or tuple")
    result = tuple(require_text(str(item), f"{field}[]") for item in value)
    if unique and len(result) != len(set(result)):
        raise ContractValidationError(f"{field} must contain unique values")
    return result


def _nonnegative(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise ContractValidationError(f"{field} must be non-negative")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ContractValidationError(f"{field} must be numeric") from exc
    if result < 0:
        raise ContractValidationError(f"{field} must be non-negative")
    return result


def _scan_for_secrets(value: Any, path: str = "$") -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            name = str(key).lower()
            if any(
                token in name
                for token in ("api_key", "apikey", "password", "secret", "access_token")
            ):
                raise ContractValidationError(
                    f"secret-like field is not allowed: {path}.{key}"
                )
            _scan_for_secrets(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _scan_for_secrets(item, f"{path}[{index}]")


def _canonical(payload: Any, field: str) -> None:
    try:
        canonical_json(payload)
    except ContractValidationError as exc:
        raise ContractValidationError(f"{field}: {exc}") from exc
    _scan_for_secrets(payload, field)


def _json_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _hash_without(payload: Mapping[str, Any], field: str) -> str:
    data = dict(payload)
    data.pop(field, None)
    return stable_hash(data)


@dataclass(frozen=True, slots=True)
class MARPCostConfig:
    """Versioned non-negative weights for exactly the eight MARP costs."""

    action_delete_cost: int
    action_replace_cost: int
    action_reorder_cost: int
    new_action_cost_by_type: dict[str, int]
    evidence_acquisition_cost: int
    state_refresh_cost: int
    hitl_cost: int
    reverification_cost: int
    certificate_loss_cost: int
    residual_risk_weight: int
    schema_version: str = MARP_COST_SCHEMA_VERSION
    action_parameter_change_cost: int = 1
    predecessor_change_cost: int = 1
    integer_scale: int = 1000
    config_hash: str = ""

    def __post_init__(self) -> None:
        if self.schema_version != MARP_COST_SCHEMA_VERSION:
            raise ContractValidationError("unsupported MARPCostConfig schema")
        if self.integer_scale < 1:
            raise ContractValidationError("integer_scale must be positive")
        for field in (
            "action_delete_cost",
            "action_replace_cost",
            "action_reorder_cost",
            "evidence_acquisition_cost",
            "state_refresh_cost",
            "hitl_cost",
            "reverification_cost",
            "certificate_loss_cost",
            "residual_risk_weight",
            "action_parameter_change_cost",
            "predecessor_change_cost",
        ):
            if not isinstance(getattr(self, field), int) or getattr(self, field) < 0:
                raise ContractValidationError(f"{field} must be a non-negative integer")
        if not isinstance(self.new_action_cost_by_type, dict):
            raise ContractValidationError("new_action_cost_by_type must be an object")
        for key, value in self.new_action_cost_by_type.items():
            require_text(str(key), "new_action_cost_by_type key")
            if not isinstance(value, int) or value < 0:
                raise ContractValidationError(
                    "new action costs must be non-negative integers"
                )
        expected = self.compute_hash()
        if self.config_hash and self.config_hash != expected:
            raise ContractValidationError("MARPCostConfig.config_hash mismatch")
        object.__setattr__(self, "config_hash", expected)

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("config_hash")
        return payload

    def compute_hash(self) -> str:
        return stable_hash(self.semantic_dict())

    def to_dict(self) -> dict[str, Any]:
        return _json_value(asdict(self))

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MARPCostConfig":
        return cls(**dict(payload))


def default_cost_config() -> MARPCostConfig:
    return MARPCostConfig(
        action_delete_cost=5,
        action_replace_cost=8,
        action_reorder_cost=3,
        new_action_cost_by_type={
            "default": 10,
            "emergency": 12,
            "verification": 6,
            "human_confirmation": 4,
        },
        evidence_acquisition_cost=4,
        state_refresh_cost=4,
        hitl_cost=6,
        reverification_cost=5,
        certificate_loss_cost=7,
        residual_risk_weight=10,
    )


@dataclass(frozen=True, slots=True)
class MARPCandidateAction:
    action_id: str
    action_type: str
    catalog_version: str
    applicability: str
    required_preconditions: tuple[dict[str, Any], ...]
    dependencies: tuple[str, ...]
    required_evidence: tuple[str, ...]
    required_state: tuple[str, ...]
    required_confirmations: tuple[str, ...]
    resource_requirements: tuple[str, ...]
    estimated_residual_risk: float
    source: str
    parameters_hash: str | None = None
    new_action_cost: int = 0

    def __post_init__(self) -> None:
        require_text(self.action_id, "candidate_action.action_id")
        require_text(self.action_type, "candidate_action.action_type")
        require_text(self.catalog_version, "candidate_action.catalog_version")
        require_enum(
            self.applicability,
            "candidate_action.applicability",
            {"ALLOWED", "UNKNOWN", "DISALLOWED"},
        )
        for field in (
            "dependencies",
            "required_evidence",
            "required_state",
            "required_confirmations",
            "resource_requirements",
        ):
            _text_tuple(getattr(self, field), f"candidate_action.{field}")
        for item in self.required_preconditions:
            _canonical(item, "candidate_action.required_preconditions")
        _nonnegative(
            self.estimated_residual_risk, "candidate_action.estimated_residual_risk"
        )
        if not isinstance(self.new_action_cost, int) or self.new_action_cost < 0:
            raise ContractValidationError(
                "candidate_action.new_action_cost must be non-negative"
            )

    def to_dict(self) -> dict[str, Any]:
        return _json_value(asdict(self))

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MARPCandidateAction":
        data = dict(payload)
        for field in (
            "required_preconditions",
            "dependencies",
            "required_evidence",
            "required_state",
            "required_confirmations",
            "resource_requirements",
        ):
            data[field] = tuple(data.get(field, ()))
        return cls(**data)


@dataclass(frozen=True, slots=True)
class MARPHardConstraint:
    constraint_id: str
    constraint_type: str
    source: str
    authority: str
    hard: bool
    scope: str
    related_ids: tuple[str, ...]
    reason_code: str
    parameters: dict[str, Any]

    def __post_init__(self) -> None:
        for field in (
            "constraint_id",
            "constraint_type",
            "source",
            "authority",
            "scope",
            "reason_code",
        ):
            require_text(getattr(self, field), f"constraint.{field}")
        _text_tuple(self.related_ids, "constraint.related_ids")
        if self.hard is not True:
            raise ContractValidationError("MARP hard constraints must have hard=true")
        _canonical(self.parameters, "constraint.parameters")

    def to_dict(self) -> dict[str, Any]:
        return _json_value(asdict(self))

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MARPHardConstraint":
        data = dict(payload)
        data["related_ids"] = tuple(data["related_ids"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class MARPProblem:
    problem_id: str
    scene_id: str
    incident_id: str
    original_plan_version_id: str
    event_id: str
    propagation_run_id: str
    mode_decision_id: str
    mode: str
    repair_scope: str
    original_steps: tuple[dict[str, Any], ...]
    preserved_step_ids: tuple[str, ...]
    mutable_step_ids: tuple[str, ...]
    removable_step_ids: tuple[str, ...]
    candidate_action_ids: tuple[str, ...]
    candidate_actions: tuple[MARPCandidateAction, ...]
    hard_obligations: tuple[dict[str, Any], ...]
    soft_objectives: tuple[dict[str, Any], ...]
    forbidden_action_ids: tuple[str, ...]
    blocked_action_ids: tuple[str, ...]
    mandatory_action_ids: tuple[str, ...]
    ordering_constraints: tuple[dict[str, Any], ...]
    precondition_constraints: tuple[dict[str, Any], ...]
    state_constraints: tuple[dict[str, Any], ...]
    evidence_constraints: tuple[dict[str, Any], ...]
    confirmation_constraints: tuple[dict[str, Any], ...]
    resource_constraints: tuple[dict[str, Any], ...]
    mode_scope_constraints: tuple[MARPHardConstraint, ...]
    current_snapshot_id: str | None
    graph_fingerprint: str
    dependency_compilation_hash: str
    invalidation_hash: str
    mode_decision_hash: str
    cost_config_hash: str
    completeness_status: str
    cost_config: MARPCostConfig
    problem_hash: str = ""
    schema_version: str = MARP_SCHEMA_VERSION
    created_at: str = "1970-01-01T00:00:00+00:00"
    real_world_execution_allowed: bool = False
    allow_persist: bool = False

    def __post_init__(self) -> None:
        require_text(self.problem_id, "MARPProblem.problem_id")
        require_enum(self.mode, "MARPProblem.mode", MODES)
        require_enum(self.repair_scope, "MARPProblem.repair_scope", SCOPES)
        if self.mode != self.repair_scope:
            raise ContractValidationError("mode and repair_scope must match")
        if self.schema_version != MARP_SCHEMA_VERSION:
            raise ContractValidationError("unsupported MARPProblem schema")
        require_utc(self.created_at, "MARPProblem.created_at")
        if (
            self.real_world_execution_allowed is not False
            or self.allow_persist is not False
        ):
            raise ContractValidationError(
                "MARP cannot authorize execution or persistence"
            )
        steps = tuple(
            require_text(str(item.get("step_id")), "original_steps.step_id")
            for item in self.original_steps
        )
        if len(steps) != len(set(steps)):
            raise ContractValidationError("original step IDs must be unique")
        candidate_ids = tuple(item.action_id for item in self.candidate_actions)
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ContractValidationError("candidate action IDs must be unique")
        if set(self.candidate_action_ids) != set(candidate_ids):
            raise ContractValidationError(
                "candidate_action_ids must match candidate_actions"
            )
        for field in (
            "preserved_step_ids",
            "mutable_step_ids",
            "removable_step_ids",
            "candidate_action_ids",
            "forbidden_action_ids",
            "blocked_action_ids",
            "mandatory_action_ids",
        ):
            _text_tuple(getattr(self, field), f"MARPProblem.{field}")
        if set(self.preserved_step_ids) & set(self.mutable_step_ids):
            raise ContractValidationError("preserved and mutable scopes overlap")
        if not set(self.preserved_step_ids) | set(self.mutable_step_ids) <= set(steps):
            raise ContractValidationError("scope references unknown step")
        for field in (
            "hard_obligations",
            "soft_objectives",
            "ordering_constraints",
            "precondition_constraints",
            "state_constraints",
            "evidence_constraints",
            "confirmation_constraints",
            "resource_constraints",
        ):
            for item in getattr(self, field):
                _canonical(item, f"MARPProblem.{field}")
        for constraint in self.mode_scope_constraints:
            if not isinstance(constraint, MARPHardConstraint):
                raise ContractValidationError(
                    "mode_scope_constraints must be MARPHardConstraint"
                )
        for field in (
            "scene_id",
            "incident_id",
            "original_plan_version_id",
            "event_id",
            "propagation_run_id",
            "mode_decision_id",
            "graph_fingerprint",
            "dependency_compilation_hash",
            "invalidation_hash",
            "mode_decision_hash",
            "cost_config_hash",
            "completeness_status",
        ):
            require_text(str(getattr(self, field)), f"MARPProblem.{field}")
        if self.cost_config_hash != self.cost_config.config_hash:
            raise ContractValidationError("problem cost_config_hash mismatch")
        _canonical(self.to_dict_without_hash(), "MARPProblem")
        expected = stable_hash(self.to_dict_without_hash())
        if self.problem_hash and self.problem_hash != expected:
            raise ContractValidationError("MARPProblem.problem_hash mismatch")
        object.__setattr__(self, "problem_hash", expected)

    def to_dict_without_hash(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("problem_hash", None)
        payload["candidate_actions"] = [
            item.to_dict() for item in self.candidate_actions
        ]
        payload["mode_scope_constraints"] = [
            item.to_dict() for item in self.mode_scope_constraints
        ]
        payload["cost_config"] = self.cost_config.to_dict()
        return _json_value(payload)

    def to_dict(self) -> dict[str, Any]:
        payload = self.to_dict_without_hash()
        payload["problem_hash"] = self.problem_hash
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MARPProblem":
        data = dict(payload)
        data["original_steps"] = tuple(data["original_steps"])
        for field in (
            "preserved_step_ids",
            "mutable_step_ids",
            "removable_step_ids",
            "candidate_action_ids",
            "hard_obligations",
            "soft_objectives",
            "forbidden_action_ids",
            "blocked_action_ids",
            "mandatory_action_ids",
            "ordering_constraints",
            "precondition_constraints",
            "state_constraints",
            "evidence_constraints",
            "confirmation_constraints",
            "resource_constraints",
        ):
            data[field] = tuple(data[field])
        data["candidate_actions"] = tuple(
            MARPCandidateAction.from_dict(item) for item in data["candidate_actions"]
        )
        data["mode_scope_constraints"] = tuple(
            MARPHardConstraint.from_dict(item)
            for item in data["mode_scope_constraints"]
        )
        data["cost_config"] = MARPCostConfig.from_dict(data["cost_config"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class MARPCostBreakdown:
    action_edit_cost: int
    new_action_cost: int
    evidence_cost: int
    state_refresh_cost: int
    hitl_cost: int
    reverification_cost: int
    certificate_loss_cost: int
    residual_risk_cost: int
    total_cost: int

    def __post_init__(self) -> None:
        values = [getattr(self, field) for field in self.__dataclass_fields__]
        if any(not isinstance(value, int) or value < 0 for value in values):
            raise ContractValidationError(
                "cost breakdown values must be non-negative integers"
            )
        if self.total_cost != sum(values[:-1]):
            raise ContractValidationError(
                "total_cost must equal the eight cost components"
            )

    def to_dict(self) -> dict[str, Any]:
        return _json_value(asdict(self))


@dataclass(frozen=True, slots=True)
class MARPSolution:
    solution_id: str
    problem_id: str
    solver_type: str
    status: str
    candidate_plan: dict[str, Any] | None
    preserved_step_ids: tuple[str, ...]
    removed_step_ids: tuple[str, ...]
    replaced_steps: tuple[dict[str, Any], ...]
    added_steps: tuple[dict[str, Any], ...]
    reordered_steps: tuple[dict[str, Any], ...]
    required_evidence_acquisitions: tuple[str, ...]
    required_state_refreshes: tuple[str, ...]
    required_hitl: tuple[str, ...]
    required_reverification_scope: str
    hard_constraints_satisfied: bool
    soft_cost_breakdown: MARPCostBreakdown
    objective_value: int | None
    optimality_status: str
    solver_statistics: dict[str, Any]
    solution_hash: str
    fallback_used: bool = False
    created_at: str = "1970-01-01T00:00:00+00:00"
    schema_version: str = MARP_SOLUTION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        require_enum(self.status, "MARP solution status", SOLUTION_STATUSES)
        require_text(self.solution_id, "solution_id")
        require_text(self.problem_id, "problem_id")
        _text_tuple(self.preserved_step_ids, "preserved_step_ids")
        for field in (
            "removed_step_ids",
            "required_evidence_acquisitions",
            "required_state_refreshes",
            "required_hitl",
        ):
            _text_tuple(getattr(self, field), field)
        require_enum(
            self.required_reverification_scope,
            "required_reverification_scope",
            {"ACTION", "SEGMENT", "ENTIRE_PLAN", "NONE"},
        )
        require_utc(self.created_at, "created_at")
        _canonical(self.candidate_plan, "candidate_plan")
        _canonical(self.solver_statistics, "solver_statistics")
        if self.schema_version != MARP_SOLUTION_SCHEMA_VERSION:
            raise ContractValidationError("unsupported MARPSolution schema")
        expected = stable_hash(self.semantic_dict())
        if self.solution_hash != expected:
            raise ContractValidationError("MARPSolution.solution_hash mismatch")

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("solution_hash")
        payload["soft_cost_breakdown"] = self.soft_cost_breakdown.to_dict()
        statistics = dict(payload.get("solver_statistics") or {})
        for field in ("wall_time_ms", "latency_ms", "elapsed_ms"):
            statistics.pop(field, None)
        payload["solver_statistics"] = statistics
        return payload

    def to_dict(self) -> dict[str, Any]:
        payload = self.semantic_dict()
        payload["solution_hash"] = self.solution_hash
        return _json_value(payload)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MARPSolution":
        data = dict(payload)
        for field in (
            "preserved_step_ids",
            "removed_step_ids",
            "required_evidence_acquisitions",
            "required_state_refreshes",
            "required_hitl",
        ):
            data[field] = tuple(data[field])
        for field in ("replaced_steps", "added_steps", "reordered_steps"):
            data[field] = tuple(data[field])
        data["soft_cost_breakdown"] = MARPCostBreakdown(**data["soft_cost_breakdown"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class AssuranceRepairResult:
    repair_run_id: str
    problem_id: str
    mode: str
    original_plan_version_id: str
    new_plan_version_id: str | None
    exact_solution: MARPSolution | None
    scalable_solution: MARPSolution | None
    selected_solution_id: str | None
    status: str
    escp_status: str
    plan_verifier_status: str
    safety_status: str
    hitl_status: str
    final_gate_status: str
    dependency_completeness: str
    new_actah_fingerprint: str | None
    new_certificate_ids: tuple[str, ...]
    release_eligibility: bool
    fallback_used: bool
    solution_hash: str
    latency_ms: float
    created_at: str
    schema_version: str = REPAIR_RESULT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        require_enum(self.mode, "AssuranceRepairResult.mode", MODES)
        require_enum(self.status, "AssuranceRepairResult.status", REPAIR_STATUSES)
        _text_tuple(self.new_certificate_ids, "new_certificate_ids")
        require_utc(self.created_at, "created_at")
        if self.release_eligibility and self.status != "REPAIR_ACCEPTED":
            raise ContractValidationError(
                "only accepted repairs may be release eligible"
            )
        if self.schema_version != REPAIR_RESULT_SCHEMA_VERSION:
            raise ContractValidationError("unsupported AssuranceRepairResult schema")

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["exact_solution"] = (
            self.exact_solution.to_dict() if self.exact_solution else None
        )
        payload["scalable_solution"] = (
            self.scalable_solution.to_dict() if self.scalable_solution else None
        )
        return _json_value(payload)


__all__ = [
    "AssuranceRepairResult",
    "MARP_COST_SCHEMA_VERSION",
    "MARP_SCHEMA_VERSION",
    "MARP_SOLUTION_SCHEMA_VERSION",
    "MARPCandidateAction",
    "MARPCostBreakdown",
    "MARPCostConfig",
    "MARPHardConstraint",
    "MARPProblem",
    "MARPSolution",
    "MODES",
    "REPAIR_RESULT_SCHEMA_VERSION",
    "REPAIR_STATUSES",
    "SCOPES",
    "SOLUTION_STATUSES",
    "default_cost_config",
]
