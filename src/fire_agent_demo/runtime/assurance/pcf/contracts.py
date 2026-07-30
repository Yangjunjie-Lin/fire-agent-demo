"""Immutable, JSON-only contracts shared by the PCF representation layer."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Mapping

from .enums import (
    EpisodeStatus,
    FrontierSelectionSource,
    HandoffStatus,
    InterfaceCompleteness,
    ObligationType,
    ProofDependencyType,
    ProofNodeType,
    SupporterType,
)
from .errors import PCFContractError


HISTORY_SCHEMA_VERSION = "a-cham-v13-full-certification-history-v1"
COMMITMENT_SCHEMA_VERSION = "a-cham-v13-proof-commitment-v1"
PCF_SCHEMA_VERSION = "a-cham-v13-proof-commitment-frontier-v1"
RELEASE_CONTRACT_SCHEMA_VERSION = "a-cham-v13-release-contract-v1"
CANONICALIZATION_VERSION = "pcf-canonical-v1"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {field.name: _json_value(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise PCFContractError("JSON object keys must be strings")
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise PCFContractError(f"arbitrary Python object is forbidden: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    try:
        return json.dumps(
            _json_value(value), sort_keys=True, separators=(",", ":"), allow_nan=False
        )
    except (TypeError, ValueError) as exc:
        raise PCFContractError(f"value is not canonical JSON: {exc}") from exc


def require_json_object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise PCFContractError(f"{field} must be a JSON object")
    result = dict(value)
    canonical_json(result)
    return result


def require_id(value: Any, field: str, *, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip():
        raise PCFContractError(f"{field} must be a non-empty ID")
    return value


def require_hash(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise PCFContractError(f"{field} must be a lowercase SHA-256 hash")
    return value


def require_timestamp(value: Any, field: str, *, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip():
        raise PCFContractError(f"{field} must be a timezone-aware timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PCFContractError(f"{field} must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise PCFContractError(f"{field} must include a timezone")
    return value


def require_unique_ids(values: tuple[str, ...], field: str) -> None:
    if len(values) != len(set(values)):
        raise PCFContractError(f"{field} must contain unique IDs")
    for value in values:
        require_id(value, f"{field}[]")


def expect_fields(payload: Mapping[str, Any], expected: set[str], name: str) -> None:
    unknown = set(payload) - expected
    missing = expected - set(payload)
    if unknown:
        raise PCFContractError(f"{name} has unknown fields: {sorted(unknown)}")
    if missing:
        raise PCFContractError(f"{name} missing fields: {sorted(missing)}")


class JSONContract:
    def to_dict(self) -> dict[str, Any]:
        return _json_value(self)

    def to_json(self, *, pretty: bool = False) -> str:
        if pretty:
            return json.dumps(self.to_dict(), sort_keys=True, indent=2) + "\n"
        return canonical_json(self)


@dataclass(frozen=True, slots=True)
class ResidualStep(JSONContract):
    step_id: str
    action_id: str
    ordinal: int
    status: str
    parameters: dict[str, Any]
    predecessor_step_ids: tuple[str, ...] = ()
    dependency_step_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "predecessor_step_ids", tuple(sorted(self.predecessor_step_ids)))
        object.__setattr__(self, "dependency_step_ids", tuple(sorted(self.dependency_step_ids)))
        require_id(self.step_id, "ResidualStep.step_id")
        require_id(self.action_id, "ResidualStep.action_id")
        if not isinstance(self.ordinal, int) or self.ordinal < 0:
            raise PCFContractError("ResidualStep.ordinal must be non-negative")
        require_id(self.status, "ResidualStep.status")
        require_json_object(self.parameters, "ResidualStep.parameters")
        require_unique_ids(self.predecessor_step_ids, "ResidualStep.predecessor_step_ids")
        require_unique_ids(self.dependency_step_ids, "ResidualStep.dependency_step_ids")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResidualStep":
        expect_fields(payload, set(cls.__dataclass_fields__), "ResidualStep")
        return cls(
            step_id=payload["step_id"], action_id=payload["action_id"],
            ordinal=payload["ordinal"], status=payload["status"],
            parameters=dict(payload["parameters"]),
            predecessor_step_ids=tuple(payload["predecessor_step_ids"]),
            dependency_step_ids=tuple(payload["dependency_step_ids"]),
        )


@dataclass(frozen=True, slots=True)
class ExecutedStepSummary(JSONContract):
    step_id: str
    action_id: str
    future_relevance: tuple[str, ...]
    still_relevant_commitment_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "future_relevance", tuple(sorted(self.future_relevance)))
        object.__setattr__(
            self,
            "still_relevant_commitment_ids",
            tuple(sorted(self.still_relevant_commitment_ids)),
        )
        require_id(self.step_id, "ExecutedStepSummary.step_id")
        require_id(self.action_id, "ExecutedStepSummary.action_id")
        require_unique_ids(self.future_relevance, "ExecutedStepSummary.future_relevance")
        require_unique_ids(
            self.still_relevant_commitment_ids,
            "ExecutedStepSummary.still_relevant_commitment_ids",
        )

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExecutedStepSummary":
        expect_fields(payload, set(cls.__dataclass_fields__), "ExecutedStepSummary")
        return cls(**{**payload, "future_relevance": tuple(payload["future_relevance"]),
                      "still_relevant_commitment_ids": tuple(payload["still_relevant_commitment_ids"])})


@dataclass(frozen=True, slots=True)
class CausalLink(JSONContract):
    causal_link_id: str
    supporter_step_id: str
    consumer_step_id: str
    condition_id: str
    supporter_id: str

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            require_id(getattr(self, name), f"CausalLink.{name}")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CausalLink":
        expect_fields(payload, set(cls.__dataclass_fields__), "CausalLink")
        return cls(**payload)


@dataclass(frozen=True, slots=True)
class SupporterAssignment(JSONContract):
    assignment_id: str
    supported_obligation_id: str
    supporter_id: str
    supporter_type: SupporterType
    source_id: str | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "supporter_type", SupporterType(self.supporter_type))
        for name in ("assignment_id", "supported_obligation_id", "supporter_id"):
            require_id(getattr(self, name), f"SupporterAssignment.{name}")
        require_id(self.source_id, "SupporterAssignment.source_id", optional=True)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SupporterAssignment":
        expect_fields(payload, set(cls.__dataclass_fields__), "SupporterAssignment")
        return cls(**payload)


@dataclass(frozen=True, slots=True)
class TypedObligation(JSONContract):
    obligation_id: str
    obligation_type: ObligationType
    subject_step_id: str | None
    required_commitment_ids: tuple[str, ...]
    deadline: str | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "obligation_type", ObligationType(self.obligation_type))
        object.__setattr__(
            self, "required_commitment_ids", tuple(sorted(self.required_commitment_ids))
        )
        require_id(self.obligation_id, "TypedObligation.obligation_id")
        require_id(self.subject_step_id, "TypedObligation.subject_step_id", optional=True)
        require_unique_ids(
            self.required_commitment_ids, "TypedObligation.required_commitment_ids"
        )
        require_timestamp(self.deadline, "TypedObligation.deadline", optional=True)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "TypedObligation":
        expect_fields(payload, set(cls.__dataclass_fields__), "TypedObligation")
        return cls(**{**payload, "required_commitment_ids": tuple(payload["required_commitment_ids"])})


@dataclass(frozen=True, slots=True)
class ResidualPlan(JSONContract):
    plan_id: str
    plan_version_id: str
    release_episode_id: str | None
    remaining_steps: tuple[ResidualStep, ...]
    executed_step_summary: tuple[ExecutedStepSummary, ...]
    causal_links: tuple[CausalLink, ...]
    supporter_assignments: tuple[SupporterAssignment, ...]
    open_preconditions: tuple[TypedObligation, ...]
    open_safety_obligations: tuple[TypedObligation, ...]
    fallback_obligations: tuple[TypedObligation, ...]
    progress_obligations: tuple[TypedObligation, ...]
    deadline_obligations: tuple[TypedObligation, ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "remaining_steps", tuple(sorted(self.remaining_steps, key=lambda item: item.ordinal))
        )
        object.__setattr__(
            self,
            "executed_step_summary",
            tuple(sorted(self.executed_step_summary, key=lambda item: item.step_id)),
        )
        object.__setattr__(
            self, "causal_links", tuple(sorted(self.causal_links, key=lambda item: item.causal_link_id))
        )
        object.__setattr__(
            self,
            "supporter_assignments",
            tuple(sorted(self.supporter_assignments, key=lambda item: item.assignment_id)),
        )
        for name in (
            "open_preconditions", "open_safety_obligations", "fallback_obligations",
            "progress_obligations", "deadline_obligations",
        ):
            object.__setattr__(
                self, name, tuple(sorted(getattr(self, name), key=lambda item: item.obligation_id))
            )
        require_id(self.plan_id, "ResidualPlan.plan_id")
        require_id(self.plan_version_id, "ResidualPlan.plan_version_id")
        require_id(self.release_episode_id, "ResidualPlan.release_episode_id", optional=True)
        step_ids = tuple(item.step_id for item in self.remaining_steps)
        executed_ids = tuple(item.step_id for item in self.executed_step_summary)
        require_unique_ids(step_ids + executed_ids, "ResidualPlan step IDs")
        known_steps = set(step_ids) | set(executed_ids)
        for link in self.causal_links:
            if link.supporter_step_id not in known_steps or link.consumer_step_id not in known_steps:
                raise PCFContractError("ResidualPlan causal link has a dangling step")
        obligations = self.all_obligations
        obligation_ids = tuple(item.obligation_id for item in obligations)
        require_unique_ids(obligation_ids, "ResidualPlan obligation IDs")
        for assignment in self.supporter_assignments:
            if assignment.supported_obligation_id not in set(obligation_ids):
                raise PCFContractError("supporter assignment has a dangling obligation")

    @property
    def all_obligations(self) -> tuple[TypedObligation, ...]:
        return (*self.open_preconditions, *self.open_safety_obligations,
                *self.fallback_obligations, *self.progress_obligations,
                *self.deadline_obligations)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResidualPlan":
        expect_fields(payload, set(cls.__dataclass_fields__), "ResidualPlan")
        values = dict(payload)
        converters = {
            "remaining_steps": ResidualStep,
            "executed_step_summary": ExecutedStepSummary,
            "causal_links": CausalLink,
            "supporter_assignments": SupporterAssignment,
            "open_preconditions": TypedObligation,
            "open_safety_obligations": TypedObligation,
            "fallback_obligations": TypedObligation,
            "progress_obligations": TypedObligation,
            "deadline_obligations": TypedObligation,
        }
        for name, model in converters.items():
            values[name] = tuple(model.from_dict(item) for item in payload[name])
        return cls(**values)


@dataclass(frozen=True, slots=True)
class ProofDependency(JSONContract):
    dependency_type: ProofDependencyType
    node_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "dependency_type", ProofDependencyType(self.dependency_type))
        require_id(self.node_id, "ProofDependency.node_id")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProofDependency":
        expect_fields(payload, set(cls.__dataclass_fields__), "ProofDependency")
        return cls(**payload)


@dataclass(frozen=True, slots=True)
class ProofDerivationNode(JSONContract):
    node_id: str
    node_type: ProofNodeType
    subject_id: str
    dependencies: tuple[ProofDependency, ...]
    supporter_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    authority_ids: tuple[str, ...]
    human_approval_ids: tuple[str, ...]
    release_episode_id: str | None
    local_variables: tuple[str, ...]
    payload: dict[str, Any]

    def __post_init__(self) -> None:
        object.__setattr__(self, "node_type", ProofNodeType(self.node_type))
        object.__setattr__(
            self,
            "dependencies",
            tuple(sorted(self.dependencies, key=lambda item: (item.dependency_type.value, item.node_id))),
        )
        for name in ("supporter_ids", "source_ids", "authority_ids", "human_approval_ids"):
            object.__setattr__(self, name, tuple(sorted(getattr(self, name))))
        object.__setattr__(self, "local_variables", tuple(sorted(self.local_variables)))
        require_id(self.node_id, "ProofDerivationNode.node_id")
        require_id(self.subject_id, "ProofDerivationNode.subject_id")
        for name in ("supporter_ids", "source_ids", "authority_ids",
                     "human_approval_ids", "local_variables"):
            require_unique_ids(getattr(self, name), f"ProofDerivationNode.{name}")
        dependency_keys = tuple(
            (item.dependency_type.value, item.node_id) for item in self.dependencies
        )
        if len(dependency_keys) != len(set(dependency_keys)):
            raise PCFContractError("ProofDerivationNode.dependencies must be unique")
        require_id(self.release_episode_id, "ProofDerivationNode.release_episode_id", optional=True)
        require_json_object(self.payload, "ProofDerivationNode.payload")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProofDerivationNode":
        expect_fields(payload, set(cls.__dataclass_fields__), "ProofDerivationNode")
        values = dict(payload)
        values["dependencies"] = tuple(ProofDependency.from_dict(item) for item in payload["dependencies"])
        for name in ("supporter_ids", "source_ids", "authority_ids",
                     "human_approval_ids", "local_variables"):
            values[name] = tuple(payload[name])
        return cls(**values)


@dataclass(frozen=True, slots=True)
class ProofDerivationGraph(JSONContract):
    graph_id: str
    nodes: tuple[ProofDerivationNode, ...]
    root_node_ids: tuple[str, ...]
    schema_version: str = "a-cham-v13-proof-derivation-graph-v1"

    def __post_init__(self) -> None:
        object.__setattr__(self, "nodes", tuple(sorted(self.nodes, key=lambda item: item.node_id)))
        object.__setattr__(self, "root_node_ids", tuple(sorted(self.root_node_ids)))
        require_id(self.graph_id, "ProofDerivationGraph.graph_id")
        if self.schema_version != "a-cham-v13-proof-derivation-graph-v1":
            raise PCFContractError("unsupported proof derivation graph schema")
        node_ids = tuple(item.node_id for item in self.nodes)
        require_unique_ids(node_ids, "ProofDerivationGraph.nodes")
        known = set(node_ids)
        require_unique_ids(self.root_node_ids, "ProofDerivationGraph.root_node_ids")
        if not set(self.root_node_ids) <= known:
            raise PCFContractError("proof graph has dangling root")
        for node in self.nodes:
            if any(item.node_id not in known for item in node.dependencies):
                raise PCFContractError("proof graph has dangling dependency")
        self._assert_acyclic()

    def _assert_acyclic(self) -> None:
        dependencies = {node.node_id: tuple(item.node_id for item in node.dependencies)
                        for node in self.nodes}
        visiting: set[str] = set()
        visited: set[str] = set()
        def visit(node_id: str) -> None:
            if node_id in visiting:
                raise PCFContractError("proof derivation graph must be acyclic")
            if node_id in visited:
                return
            visiting.add(node_id)
            for child in dependencies[node_id]:
                visit(child)
            visiting.remove(node_id)
            visited.add(node_id)
        for node_id in sorted(dependencies):
            visit(node_id)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProofDerivationGraph":
        expect_fields(payload, set(cls.__dataclass_fields__), "ProofDerivationGraph")
        return cls(graph_id=payload["graph_id"],
                   nodes=tuple(ProofDerivationNode.from_dict(item) for item in payload["nodes"]),
                   root_node_ids=tuple(payload["root_node_ids"]),
                   schema_version=payload["schema_version"])


@dataclass(frozen=True, slots=True)
class ReleaseEpisode(JSONContract):
    release_episode_id: str
    parent_episode_id: str | None
    episode_status: EpisodeStatus
    handoff_status: HandoffStatus
    started_at: str
    closed_at: str | None
    schema_version: str = "a-cham-v13-release-episode-v1"

    def __post_init__(self) -> None:
        object.__setattr__(self, "episode_status", EpisodeStatus(self.episode_status))
        object.__setattr__(self, "handoff_status", HandoffStatus(self.handoff_status))
        require_id(self.release_episode_id, "ReleaseEpisode.release_episode_id")
        require_id(self.parent_episode_id, "ReleaseEpisode.parent_episode_id", optional=True)
        if self.parent_episode_id == self.release_episode_id:
            raise PCFContractError("release episode cannot parent itself")
        require_timestamp(self.started_at, "ReleaseEpisode.started_at")
        require_timestamp(self.closed_at, "ReleaseEpisode.closed_at", optional=True)
        if self.closed_at is not None and datetime.fromisoformat(
            self.closed_at.replace("Z", "+00:00")
        ) < datetime.fromisoformat(self.started_at.replace("Z", "+00:00")):
            raise PCFContractError("ReleaseEpisode.closed_at precedes started_at")
        if self.episode_status is EpisodeStatus.OPEN and self.closed_at is not None:
            raise PCFContractError("open release episode cannot have closed_at")
        if self.episode_status in {EpisodeStatus.CLOSED, EpisodeStatus.ABORTED} and self.closed_at is None:
            raise PCFContractError("closed or aborted episode requires closed_at")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReleaseEpisode":
        expect_fields(payload, set(cls.__dataclass_fields__), "ReleaseEpisode")
        return cls(**payload)


@dataclass(frozen=True, slots=True)
class ReleaseContract(JSONContract):
    contract_id: str
    release_episode_id: str
    parent_episode_id: str | None
    mission_contract: dict[str, Any]
    fallback_contract: dict[str, Any]
    environment_assumptions: tuple[str, ...]
    dispatch_token_version: str
    episode_status: EpisodeStatus
    handoff_status: HandoffStatus
    started_at: str
    closed_at: str | None
    schema_version: str = RELEASE_CONTRACT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "episode_status", EpisodeStatus(self.episode_status))
        object.__setattr__(self, "handoff_status", HandoffStatus(self.handoff_status))
        object.__setattr__(
            self, "environment_assumptions", tuple(sorted(self.environment_assumptions))
        )
        for name in ("contract_id", "release_episode_id", "dispatch_token_version"):
            require_id(getattr(self, name), f"ReleaseContract.{name}")
        require_id(self.parent_episode_id, "ReleaseContract.parent_episode_id", optional=True)
        require_json_object(self.mission_contract, "ReleaseContract.mission_contract")
        require_json_object(self.fallback_contract, "ReleaseContract.fallback_contract")
        require_unique_ids(self.environment_assumptions, "ReleaseContract.environment_assumptions")
        require_timestamp(self.started_at, "ReleaseContract.started_at")
        require_timestamp(self.closed_at, "ReleaseContract.closed_at", optional=True)
        if self.closed_at is not None and datetime.fromisoformat(
            self.closed_at.replace("Z", "+00:00")
        ) < datetime.fromisoformat(self.started_at.replace("Z", "+00:00")):
            raise PCFContractError("ReleaseContract.closed_at precedes started_at")
        if self.episode_status is EpisodeStatus.OPEN and self.closed_at is not None:
            raise PCFContractError("open release contract cannot have closed_at")
        if self.episode_status in {EpisodeStatus.CLOSED, EpisodeStatus.ABORTED} and self.closed_at is None:
            raise PCFContractError("closed or aborted release contract requires closed_at")
        if self.schema_version != RELEASE_CONTRACT_SCHEMA_VERSION:
            raise PCFContractError("unsupported release contract schema")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ReleaseContract":
        expect_fields(payload, set(cls.__dataclass_fields__), "ReleaseContract")
        return cls(**{**payload, "environment_assumptions": tuple(payload["environment_assumptions"])})


@dataclass(frozen=True, slots=True)
class AuditLogReference(JSONContract):
    log_id: str
    log_hash: str
    start_sequence: int
    end_sequence: int
    external_reference: str

    def __post_init__(self) -> None:
        require_id(self.log_id, "AuditLogReference.log_id")
        require_hash(self.log_hash, "AuditLogReference.log_hash")
        require_id(self.external_reference, "AuditLogReference.external_reference")
        if (not isinstance(self.start_sequence, int) or not isinstance(self.end_sequence, int)
                or self.start_sequence < 0 or self.end_sequence < self.start_sequence):
            raise PCFContractError("audit log range is invalid")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "AuditLogReference":
        expect_fields(payload, set(cls.__dataclass_fields__), "AuditLogReference")
        return cls(**payload)


@dataclass(frozen=True, slots=True)
class EnvironmentInterface(JSONContract):
    interface_id: str
    future_readable_fields: tuple[str, ...]
    future_mutable_fields: tuple[str, ...]
    observation_schema_version: str
    mutation_schema_version: str
    completeness: InterfaceCompleteness

    def __post_init__(self) -> None:
        object.__setattr__(self, "completeness", InterfaceCompleteness(self.completeness))
        object.__setattr__(
            self, "future_readable_fields", tuple(sorted(self.future_readable_fields))
        )
        object.__setattr__(
            self, "future_mutable_fields", tuple(sorted(self.future_mutable_fields))
        )
        for name in ("interface_id", "observation_schema_version", "mutation_schema_version"):
            require_id(getattr(self, name), f"EnvironmentInterface.{name}")
        require_unique_ids(self.future_readable_fields, "EnvironmentInterface.future_readable_fields")
        require_unique_ids(self.future_mutable_fields, "EnvironmentInterface.future_mutable_fields")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "EnvironmentInterface":
        expect_fields(payload, set(cls.__dataclass_fields__), "EnvironmentInterface")
        return cls(**{**payload,
                      "future_readable_fields": tuple(payload["future_readable_fields"]),
                      "future_mutable_fields": tuple(payload["future_mutable_fields"])})


@dataclass(frozen=True, slots=True)
class FrontierSelectionProvenance(JSONContract):
    source: FrontierSelectionSource
    specification_id: str
    selected_commitment_ids: tuple[str, ...]
    selected_proof_node_ids: tuple[str, ...]
    rationale: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "source", FrontierSelectionSource(self.source))
        object.__setattr__(
            self, "selected_commitment_ids", tuple(sorted(self.selected_commitment_ids))
        )
        object.__setattr__(
            self, "selected_proof_node_ids", tuple(sorted(self.selected_proof_node_ids))
        )
        if self.source is FrontierSelectionSource.FUTURE_COMPILER:
            raise PCFContractError("FUTURE_COMPILER is unavailable in Batch 1")
        require_id(self.specification_id, "FrontierSelectionProvenance.specification_id")
        require_id(self.rationale, "FrontierSelectionProvenance.rationale")
        require_unique_ids(self.selected_commitment_ids, "selected_commitment_ids")
        require_unique_ids(self.selected_proof_node_ids, "selected_proof_node_ids")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FrontierSelectionProvenance":
        expect_fields(payload, set(cls.__dataclass_fields__), "FrontierSelectionProvenance")
        return cls(**{**payload,
                      "selected_commitment_ids": tuple(payload["selected_commitment_ids"]),
                      "selected_proof_node_ids": tuple(payload["selected_proof_node_ids"])})


__all__ = [name for name in globals() if not name.startswith("_")]
