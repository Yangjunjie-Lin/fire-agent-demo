"""Immutable contracts for Prompt 7 analyses and four-mode decisions."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any, Mapping

from ..contracts.common import (
    ContractValidationError,
    canonical_json,
    require_text,
    require_utc,
    stable_hash,
)
from .enums import (
    AnalysisMethod,
    AssumptionStatus,
    AssuranceResponseMode,
    DecisionStatus,
    FeasibilityStatus,
)
from .reason_codes import REASON_CODES


MODE_DECISION_SCHEMA_VERSION = "a-cham-assurance-mode-decision-v1"
MODE_SELECTION_RUN_SCHEMA_VERSION = "a-cham-mode-selection-run-v1"


def _tuple_text(values: Any, field: str, *, unique: bool = True) -> tuple[str, ...]:
    if not isinstance(values, (tuple, list)):
        raise ContractValidationError(f"{field} must be a tuple or list")
    result = tuple(require_text(str(item), f"{field}[]") for item in values)
    if unique and len(result) != len(set(result)):
        raise ContractValidationError(f"{field} must contain unique values")
    return result


def _reason_codes(values: Any, field: str = "reason_codes") -> tuple[str, ...]:
    result = _tuple_text(values, field)
    unknown = set(result) - REASON_CODES
    if unknown:
        raise ContractValidationError(f"unknown reason codes: {sorted(unknown)}")
    return result


def _validate_hash(actual: str, payload: Mapping[str, Any], field: str) -> None:
    require_text(actual, field)
    expected = stable_hash(payload)
    if actual != expected:
        raise ContractValidationError(f"{field} mismatch")


@dataclass(frozen=True, slots=True)
class AffectedSegment:
    segment_id: str
    start_step: str
    end_step: str
    member_steps: tuple[str, ...]
    entry_dependencies: tuple[str, ...]
    exit_dependencies: tuple[str, ...]
    upstream_unaffected_steps: tuple[str, ...]
    downstream_affected_steps: tuple[str, ...]
    parallel_independent_steps: tuple[str, ...]
    critical_obligations_in_segment: tuple[str, ...]

    def __post_init__(self) -> None:
        require_text(self.segment_id, "segment_id")
        require_text(self.start_step, "start_step")
        require_text(self.end_step, "end_step")
        for field in self.__dataclass_fields__:
            if field.endswith("steps") or field in {
                "member_steps",
                "entry_dependencies",
                "exit_dependencies",
                "critical_obligations_in_segment",
            }:
                _tuple_text(getattr(self, field), field)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AffectedSegment":
        data = dict(payload)
        for field in cls.__dataclass_fields__:
            if field not in {"segment_id", "start_step", "end_step"}:
                data[field] = tuple(data[field])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class SegmentAnalysis:
    segments: tuple[AffectedSegment, ...]
    independent_affected_regions: int
    cycle_detected: bool
    analysis_complete: bool
    reason_codes: tuple[str, ...]
    analysis_hash: str

    def __post_init__(self) -> None:
        if self.independent_affected_regions < 0:
            raise ContractValidationError(
                "independent_affected_regions cannot be negative"
            )
        _reason_codes(self.reason_codes)
        if self.analysis_hash:
            _validate_hash(self.analysis_hash, self.semantic_dict(), "analysis_hash")

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("analysis_hash")
        return payload

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SegmentAnalysis":
        data = dict(payload)
        data["segments"] = tuple(
            AffectedSegment.from_dict(item) for item in data["segments"]
        )
        data["reason_codes"] = tuple(data["reason_codes"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class ImpactFeatures:
    hard_block_detected: bool
    critical_assurance_lost: bool
    affected_action_count: int
    critical_affected_action_count: int
    affected_step_count: int
    affected_downstream_count: int
    affected_step_ratio: float
    affected_action_ratio: float
    affected_components_count: int
    independent_affected_regions: int
    contiguous_affected_segments: int
    invalidated_obligation_count: int
    critical_obligation_loss_count: int
    release_obligation_loss: bool
    revoked_certificate_count: int
    critical_certificate_revoked: bool
    recheck_required_certificate_count: int
    valid_alternative_support_count: int
    valid_alternative_action_count: int
    unknown_critical_count: int
    conflicted_critical_count: int
    resource_bundle_changed: bool
    policy_bundle_changed: bool
    rule_bundle_changed: bool
    action_catalog_changed: bool
    currently_executing_action_affected: bool
    next_executable_action_affected: bool
    feature_hash: str

    def __post_init__(self) -> None:
        for field, value in asdict(self).items():
            if field.endswith("_count") or field in {
                "independent_affected_regions",
                "contiguous_affected_segments",
            }:
                if value < 0:
                    raise ContractValidationError(f"{field} cannot be negative")
        for field in ("affected_step_ratio", "affected_action_ratio"):
            value = getattr(self, field)
            if value < 0.0 or value > 1.0:
                raise ContractValidationError(f"{field} must be in [0,1]")
        if self.feature_hash:
            _validate_hash(self.feature_hash, self.semantic_dict(), "feature_hash")

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("feature_hash")
        return payload

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ImpactFeatures":
        return cls(**dict(payload))


@dataclass(frozen=True, slots=True)
class AssuranceCutSet:
    cut_id: str
    target_id: str
    member_ids: tuple[str, ...]
    is_critical: bool
    is_invalidated: bool
    is_partially_hit: bool

    def __post_init__(self) -> None:
        _tuple_text(self.member_ids, "member_ids")
        expected = f"ACUT_{stable_hash({'target_id': self.target_id, 'members': sorted(self.member_ids)})[:24].upper()}"
        if self.cut_id != expected:
            raise ContractValidationError("cut_id mismatch")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AssuranceCutSet":
        data = dict(payload)
        data["member_ids"] = tuple(data["member_ids"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class TargetCutAnalysis:
    target_id: str
    target_node_id: str
    minimal_cut_sets: tuple[AssuranceCutSet, ...]
    alternative_paths_remaining: int
    analysis_complete: bool
    reason_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        _reason_codes(self.reason_codes)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TargetCutAnalysis":
        data = dict(payload)
        data["minimal_cut_sets"] = tuple(
            AssuranceCutSet.from_dict(item) for item in data["minimal_cut_sets"]
        )
        data["reason_codes"] = tuple(data["reason_codes"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class AssuranceCutAnalysis:
    targets: tuple[TargetCutAnalysis, ...]
    analysis_method: str
    analysis_complete: bool
    graph_fingerprint: str
    target_subgraph_size: int
    cut_enumeration_count: int
    proof_path_count: int
    latency_ms: float
    reason_codes: tuple[str, ...]
    analysis_hash: str

    def __post_init__(self) -> None:
        AnalysisMethod(self.analysis_method)
        _reason_codes(self.reason_codes)
        if self.analysis_hash:
            _validate_hash(self.analysis_hash, self.semantic_dict(), "analysis_hash")

    @property
    def critical_cut_hits(self) -> tuple[AssuranceCutSet, ...]:
        return tuple(
            cut
            for target in self.targets
            for cut in target.minimal_cut_sets
            if cut.is_critical and cut.is_invalidated
        )

    @property
    def partially_hit_cut_sets(self) -> tuple[AssuranceCutSet, ...]:
        return tuple(
            cut
            for target in self.targets
            for cut in target.minimal_cut_sets
            if cut.is_partially_hit
        )

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("latency_ms")
        payload.pop("analysis_hash")
        return payload

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AssuranceCutAnalysis":
        data = dict(payload)
        data["targets"] = tuple(
            TargetCutAnalysis.from_dict(item) for item in data["targets"]
        )
        data["reason_codes"] = tuple(data["reason_codes"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class TargetDominatorResult:
    target_id: str
    target_node_id: str
    dominator_ids: tuple[str, ...]
    critical_dominator_ids: tuple[str, ...]
    invalidated_dominator_ids: tuple[str, ...]
    dominator_scope: tuple[str, ...]
    analysis_complete: bool
    reason_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        for field in (
            "dominator_ids",
            "critical_dominator_ids",
            "invalidated_dominator_ids",
            "dominator_scope",
        ):
            _tuple_text(getattr(self, field), field)
        _reason_codes(self.reason_codes)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TargetDominatorResult":
        data = dict(payload)
        for field in (
            "dominator_ids",
            "critical_dominator_ids",
            "invalidated_dominator_ids",
            "dominator_scope",
            "reason_codes",
        ):
            data[field] = tuple(data[field])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class AssuranceDominatorAnalysis:
    targets: tuple[TargetDominatorResult, ...]
    analysis_method: str
    analysis_complete: bool
    graph_fingerprint: str
    traversal_count: int
    target_subgraph_size: int
    latency_ms: float
    reason_codes: tuple[str, ...]
    analysis_hash: str

    def __post_init__(self) -> None:
        AnalysisMethod(self.analysis_method)
        _reason_codes(self.reason_codes)
        if self.analysis_hash:
            _validate_hash(self.analysis_hash, self.semantic_dict(), "analysis_hash")

    @property
    def invalidated_critical_dominator_ids(self) -> tuple[str, ...]:
        return tuple(
            sorted(
                {
                    item
                    for target in self.targets
                    for item in target.invalidated_dominator_ids
                    if item in target.critical_dominator_ids
                }
            )
        )

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("latency_ms")
        payload.pop("analysis_hash")
        return payload

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AssuranceDominatorAnalysis":
        data = dict(payload)
        data["targets"] = tuple(
            TargetDominatorResult.from_dict(item) for item in data["targets"]
        )
        data["reason_codes"] = tuple(data["reason_codes"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class GlobalPlanAssumption:
    assumption_id: str
    assumption_type: str
    source: str
    status: str
    is_hard: bool
    affected_by_event_types: tuple[str, ...]
    supporting_dependency_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        AssumptionStatus(self.status)
        _tuple_text(self.affected_by_event_types, "affected_by_event_types")
        _tuple_text(self.supporting_dependency_ids, "supporting_dependency_ids")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "GlobalPlanAssumption":
        data = dict(payload)
        data["affected_by_event_types"] = tuple(data["affected_by_event_types"])
        data["supporting_dependency_ids"] = tuple(data["supporting_dependency_ids"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class GlobalAssumptionAnalysis:
    assumptions: tuple[GlobalPlanAssumption, ...]
    failed_assumption_ids: tuple[str, ...]
    uncertain_assumption_ids: tuple[str, ...]
    analysis_complete: bool
    analysis_hash: str

    def __post_init__(self) -> None:
        _tuple_text(self.failed_assumption_ids, "failed_assumption_ids")
        _tuple_text(self.uncertain_assumption_ids, "uncertain_assumption_ids")
        if self.analysis_hash:
            _validate_hash(self.analysis_hash, self.semantic_dict(), "analysis_hash")

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("analysis_hash")
        return payload

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "GlobalAssumptionAnalysis":
        data = dict(payload)
        data["assumptions"] = tuple(
            GlobalPlanAssumption.from_dict(item) for item in data["assumptions"]
        )
        data["failed_assumption_ids"] = tuple(data["failed_assumption_ids"])
        data["uncertain_assumption_ids"] = tuple(data["uncertain_assumption_ids"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class AlternativeSupport:
    alternative_id: str
    kind: str
    target_id: str
    source_object_ids: tuple[str, ...]
    action_id: str | None
    status: str
    verified: bool
    catalog_member: bool
    plan_version_compatible: bool
    source: str

    def __post_init__(self) -> None:
        AssumptionStatus(self.status)
        _tuple_text(self.source_object_ids, "source_object_ids")
        prohibited_sources = ("LLM", "AGENT_BRAIN", "MODEL_GENERATED")
        if any(token in self.source.upper() for token in prohibited_sources):
            raise ContractValidationError(
                "model-generated alternatives are not valid inputs"
            )

    @property
    def available(self) -> bool:
        return bool(
            self.status == AssumptionStatus.VALID.value
            and self.verified
            and self.plan_version_compatible
            and (self.action_id is None or self.catalog_member)
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AlternativeSupport":
        data = dict(payload)
        data["source_object_ids"] = tuple(data["source_object_ids"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class AlternativeSupportAnalysis:
    alternatives: tuple[AlternativeSupport, ...]
    valid_alternative_support_ids: tuple[str, ...]
    valid_alternative_action_ids: tuple[str, ...]
    targets_without_valid_alternatives: tuple[str, ...]
    analysis_complete: bool
    reason_codes: tuple[str, ...]
    analysis_hash: str

    def __post_init__(self) -> None:
        for field in (
            "valid_alternative_support_ids",
            "valid_alternative_action_ids",
            "targets_without_valid_alternatives",
        ):
            _tuple_text(getattr(self, field), field)
        _reason_codes(self.reason_codes)
        if self.analysis_hash:
            _validate_hash(self.analysis_hash, self.semantic_dict(), "analysis_hash")

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("analysis_hash")
        return payload

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AlternativeSupportAnalysis":
        data = dict(payload)
        data["alternatives"] = tuple(
            AlternativeSupport.from_dict(item) for item in data["alternatives"]
        )
        for field in (
            "valid_alternative_support_ids",
            "valid_alternative_action_ids",
            "targets_without_valid_alternatives",
            "reason_codes",
        ):
            data[field] = tuple(data[field])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class LocalRepairFeasibility:
    feasible: bool
    feasibility_status: str
    affected_segments: tuple[str, ...]
    candidate_replacement_actions: tuple[str, ...]
    candidate_alternative_supports: tuple[str, ...]
    preservable_prefix: tuple[str, ...]
    preservable_suffix: tuple[str, ...]
    hard_obligations_to_restore: tuple[str, ...]
    required_state_refreshes: tuple[str, ...]
    required_evidence_refreshes: tuple[str, ...]
    required_hitl: tuple[str, ...]
    global_constraints_preserved: bool
    blocking_reasons: tuple[str, ...]
    analysis_hash: str

    def __post_init__(self) -> None:
        status = FeasibilityStatus(self.feasibility_status)
        if self.feasible != (status is FeasibilityStatus.FEASIBLE):
            raise ContractValidationError(
                "feasible flag and feasibility_status disagree"
            )
        for field in self.__dataclass_fields__:
            if field.endswith("s") and field not in {"feasibility_status"}:
                value = getattr(self, field)
                if isinstance(value, tuple):
                    _tuple_text(value, field)
        _reason_codes(self.blocking_reasons, "blocking_reasons")
        if self.analysis_hash:
            _validate_hash(self.analysis_hash, self.semantic_dict(), "analysis_hash")

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("analysis_hash")
        return payload

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "LocalRepairFeasibility":
        data = dict(payload)
        for field, value in tuple(data.items()):
            if isinstance(value, list):
                data[field] = tuple(value)
        return cls(**data)


@dataclass(frozen=True, slots=True)
class HardInvariantAnalysis:
    violated_invariants: tuple[str, ...]
    at_risk_actions: tuple[str, ...]
    currently_executing_violation: bool
    next_step_violation: bool
    immediate_block_required: bool
    reason_codes: tuple[str, ...]
    analysis_hash: str

    def __post_init__(self) -> None:
        _tuple_text(self.violated_invariants, "violated_invariants")
        _tuple_text(self.at_risk_actions, "at_risk_actions")
        _reason_codes(self.reason_codes)
        if self.analysis_hash:
            _validate_hash(self.analysis_hash, self.semantic_dict(), "analysis_hash")

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("analysis_hash")
        return payload

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "HardInvariantAnalysis":
        data = dict(payload)
        for field in ("violated_invariants", "at_risk_actions", "reason_codes"):
            data[field] = tuple(data[field])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class DecisionTraceEntry:
    rule_id: str
    evaluation_order: int
    condition: str
    input_values: dict[str, Any]
    result: str
    evidence_object_ids: tuple[str, ...]
    overridden_by_higher_priority_rule: bool
    timestamp: str

    def __post_init__(self) -> None:
        require_text(self.rule_id, "rule_id")
        if self.evaluation_order < 1:
            raise ContractValidationError("evaluation_order must be positive")
        if self.result not in {"MATCHED", "NOT_MATCHED", "NOT_EVALUATED"}:
            raise ContractValidationError("invalid trace result")
        canonical_json(self.input_values)
        _tuple_text(self.evidence_object_ids, "evidence_object_ids")
        require_utc(self.timestamp, "timestamp")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "DecisionTraceEntry":
        data = dict(payload)
        data["evidence_object_ids"] = tuple(data["evidence_object_ids"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class RecommendedNextStage:
    recommended_next_stage: str
    required_inputs: tuple[str, ...]
    required_constraints: tuple[str, ...]
    affected_scope: tuple[str, ...]
    must_preserve: tuple[str, ...]
    must_not_execute: tuple[str, ...]

    def __post_init__(self) -> None:
        for field in self.__dataclass_fields__:
            if field != "recommended_next_stage":
                _tuple_text(getattr(self, field), field)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RecommendedNextStage":
        data = dict(payload)
        for field in cls.__dataclass_fields__:
            if field != "recommended_next_stage":
                data[field] = tuple(data[field])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class AssuranceModeDecision:
    decision_id: str
    plan_id: str
    plan_version_id: str
    event_id: str
    propagation_run_id: str
    selected_mode: str
    decision_status: str
    mode_confidence_status: str
    direct_causes: tuple[str, ...]
    reason_codes: tuple[str, ...]
    affected_obligation_ids: tuple[str, ...]
    affected_action_ids: tuple[str, ...]
    affected_plan_step_ids: tuple[str, ...]
    affected_downstream_step_ids: tuple[str, ...]
    critical_cut_hits: tuple[str, ...]
    dominator_hits: tuple[str, ...]
    hard_invariant_violations: tuple[str, ...]
    available_alternative_supports: tuple[str, ...]
    local_repair_feasibility: LocalRepairFeasibility
    global_assumption_failures: tuple[str, ...]
    immediate_block_reasons: tuple[str, ...]
    dependency_completeness_assumption_satisfied: bool
    graph_fingerprint: str
    propagation_hash: str
    cut_analysis_hash: str
    dominator_analysis_hash: str
    local_feasibility_hash: str
    selector_name: str
    selector_version: str
    config_hash: str
    decision_trace: tuple[DecisionTraceEntry, ...]
    recommendation: RecommendedNextStage
    decision_hash: str
    created_at: str
    schema_version: str = MODE_DECISION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        AssuranceResponseMode(self.selected_mode)
        DecisionStatus(self.decision_status)
        if self.mode_confidence_status != self.decision_status:
            raise ContractValidationError(
                "mode_confidence_status must equal decision_status"
            )
        for field in (
            "direct_causes",
            "affected_obligation_ids",
            "affected_action_ids",
            "affected_plan_step_ids",
            "affected_downstream_step_ids",
            "critical_cut_hits",
            "dominator_hits",
            "hard_invariant_violations",
            "available_alternative_supports",
            "global_assumption_failures",
            "immediate_block_reasons",
        ):
            _tuple_text(getattr(self, field), field)
        _reason_codes(self.reason_codes)
        for field in (
            "decision_id",
            "plan_id",
            "plan_version_id",
            "event_id",
            "propagation_run_id",
            "graph_fingerprint",
            "propagation_hash",
            "cut_analysis_hash",
            "dominator_analysis_hash",
            "local_feasibility_hash",
            "selector_name",
            "selector_version",
            "config_hash",
        ):
            require_text(getattr(self, field), field)
        require_utc(self.created_at, "created_at")
        if self.schema_version != MODE_DECISION_SCHEMA_VERSION:
            raise ContractValidationError("unsupported AssuranceModeDecision schema")
        if self.decision_hash:
            _validate_hash(self.decision_hash, self.semantic_dict(), "decision_hash")

    @property
    def real_world_execution_allowed(self) -> bool:
        return False

    def semantic_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("decision_hash")
        return payload

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AssuranceModeDecision":
        data = dict(payload)
        tuple_fields = {
            "direct_causes",
            "reason_codes",
            "affected_obligation_ids",
            "affected_action_ids",
            "affected_plan_step_ids",
            "affected_downstream_step_ids",
            "critical_cut_hits",
            "dominator_hits",
            "hard_invariant_violations",
            "available_alternative_supports",
            "global_assumption_failures",
            "immediate_block_reasons",
        }
        for field in tuple_fields:
            data[field] = tuple(data[field])
        data["local_repair_feasibility"] = LocalRepairFeasibility.from_dict(
            data["local_repair_feasibility"]
        )
        data["decision_trace"] = tuple(
            DecisionTraceEntry.from_dict(item) for item in data["decision_trace"]
        )
        data["recommendation"] = RecommendedNextStage.from_dict(data["recommendation"])
        return cls(**data)


@dataclass(frozen=True, slots=True)
class ModeSelectionRunRecord:
    mode_selection_run_id: str
    decision_id: str
    plan_version_id: str
    event_id: str
    propagation_run_id: str
    graph_fingerprint: str
    propagation_hash: str
    selected_mode: str
    decision_status: str
    reason_codes: tuple[str, ...]
    cut_analysis_hash: str
    dominator_analysis_hash: str
    local_feasibility_hash: str
    decision_hash: str
    selector_name: str
    selector_version: str
    config_hash: str
    result_payload: dict[str, Any]
    created_at: str
    schema_version: str = MODE_SELECTION_RUN_SCHEMA_VERSION

    def __post_init__(self) -> None:
        AssuranceResponseMode(self.selected_mode)
        DecisionStatus(self.decision_status)
        _reason_codes(self.reason_codes)
        normalized_payload = json.loads(canonical_json(self.result_payload))
        object.__setattr__(self, "result_payload", normalized_payload)
        require_utc(self.created_at, "created_at")
        if self.schema_version != MODE_SELECTION_RUN_SCHEMA_VERSION:
            raise ContractValidationError("unsupported ModeSelectionRunRecord schema")


__all__ = [
    "MODE_DECISION_SCHEMA_VERSION",
    "MODE_SELECTION_RUN_SCHEMA_VERSION",
    "AffectedSegment",
    "AlternativeSupport",
    "AlternativeSupportAnalysis",
    "AssuranceCutAnalysis",
    "AssuranceCutSet",
    "AssuranceDominatorAnalysis",
    "AssuranceModeDecision",
    "DecisionTraceEntry",
    "GlobalAssumptionAnalysis",
    "GlobalPlanAssumption",
    "HardInvariantAnalysis",
    "ImpactFeatures",
    "LocalRepairFeasibility",
    "ModeSelectionRunRecord",
    "RecommendedNextStage",
    "SegmentAnalysis",
    "TargetCutAnalysis",
    "TargetDominatorResult",
]
