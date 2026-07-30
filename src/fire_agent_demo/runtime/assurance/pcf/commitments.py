"""Typed proof commitments and their planning-relevant identities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

from .contracts import (
    COMMITMENT_SCHEMA_VERSION,
    JSONContract,
    expect_fields,
    require_hash,
    require_id,
    require_timestamp,
    require_unique_ids,
)
from .enums import CommitmentDependencyType, CommitmentLifecycle, CommitmentType
from .errors import PCFContractError


@dataclass(frozen=True, slots=True)
class CommitmentDependency(JSONContract):
    dependency_id: str
    dependency_type: CommitmentDependencyType
    target_commitment_id: str | None
    target_proof_node_id: str | None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "dependency_type", CommitmentDependencyType(self.dependency_type)
        )
        require_id(self.dependency_id, "CommitmentDependency.dependency_id")
        require_id(
            self.target_commitment_id,
            "CommitmentDependency.target_commitment_id",
            optional=True,
        )
        require_id(
            self.target_proof_node_id,
            "CommitmentDependency.target_proof_node_id",
            optional=True,
        )
        if (self.target_commitment_id is None) == (self.target_proof_node_id is None):
            raise PCFContractError(
                "commitment dependency must target exactly one typed object"
            )

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CommitmentDependency":
        expect_fields(payload, set(cls.__dataclass_fields__), "CommitmentDependency")
        return cls(**payload)


@dataclass(frozen=True, slots=True)
class ProofCommitment(JSONContract):
    commitment_id: str
    commitment_type: CommitmentType
    subject_id: str
    supporter_id: str | None
    source_id: str | None
    authority_id: str | None
    human_approval_id: str | None
    release_episode_id: str | None
    lifecycle: CommitmentLifecycle | None
    mutable_fields: tuple[str, ...]
    bound_fields: tuple[str, ...]
    consumed_fields: tuple[str, ...]
    discharged_fields: tuple[str, ...]
    future_readable_fields: tuple[str, ...]
    future_mutable_fields: tuple[str, ...]
    dependencies: tuple[CommitmentDependency, ...]
    valid_from: str
    valid_until: str | None
    provenance_hash: str
    schema_version: str = COMMITMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "commitment_type", CommitmentType(self.commitment_type))
        if self.lifecycle is not None:
            object.__setattr__(self, "lifecycle", CommitmentLifecycle(self.lifecycle))
        for name in (
            "mutable_fields", "bound_fields", "consumed_fields", "discharged_fields",
            "future_readable_fields", "future_mutable_fields",
        ):
            object.__setattr__(self, name, tuple(sorted(getattr(self, name))))
        object.__setattr__(
            self, "dependencies", tuple(sorted(self.dependencies, key=lambda item: item.dependency_id))
        )
        require_id(self.commitment_id, "ProofCommitment.commitment_id")
        require_id(self.subject_id, "ProofCommitment.subject_id")
        for name in (
            "supporter_id", "source_id", "authority_id", "human_approval_id",
            "release_episode_id",
        ):
            require_id(getattr(self, name), f"ProofCommitment.{name}", optional=True)
        field_sets = (
            "mutable_fields", "bound_fields", "consumed_fields", "discharged_fields",
            "future_readable_fields", "future_mutable_fields",
        )
        for name in field_sets:
            require_unique_ids(getattr(self, name), f"ProofCommitment.{name}")
        state_sets = [
            set(self.mutable_fields), set(self.bound_fields), set(self.consumed_fields),
            set(self.discharged_fields),
        ]
        if any(left & right for index, left in enumerate(state_sets)
               for right in state_sets[index + 1:]):
            raise PCFContractError("commitment proof-field lifecycle sets must be disjoint")
        if set(self.future_mutable_fields) - set(self.mutable_fields):
            raise PCFContractError("future-mutable fields must currently be mutable")
        if set(self.future_readable_fields) & set(self.discharged_fields):
            raise PCFContractError("discharged fields cannot remain future-readable")
        if self.lifecycle is CommitmentLifecycle.CONSUMED and not self.consumed_fields:
            raise PCFContractError("CONSUMED commitment requires consumed_fields")
        if self.lifecycle is CommitmentLifecycle.DISCHARGED and not self.discharged_fields:
            raise PCFContractError("DISCHARGED commitment requires discharged_fields")
        dependency_ids = tuple(item.dependency_id for item in self.dependencies)
        require_unique_ids(dependency_ids, "ProofCommitment.dependencies")
        require_timestamp(self.valid_from, "ProofCommitment.valid_from")
        require_timestamp(self.valid_until, "ProofCommitment.valid_until", optional=True)
        if self.valid_until is not None:
            start = datetime.fromisoformat(self.valid_from.replace("Z", "+00:00"))
            end = datetime.fromisoformat(self.valid_until.replace("Z", "+00:00"))
            if end < start:
                raise PCFContractError("ProofCommitment.valid_until precedes valid_from")
        require_hash(self.provenance_hash, "ProofCommitment.provenance_hash")
        if self.schema_version != COMMITMENT_SCHEMA_VERSION:
            raise PCFContractError("unsupported proof commitment schema")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProofCommitment":
        expect_fields(payload, set(cls.__dataclass_fields__), "ProofCommitment")
        values = dict(payload)
        for name in (
            "mutable_fields", "bound_fields", "consumed_fields", "discharged_fields",
            "future_readable_fields", "future_mutable_fields",
        ):
            values[name] = tuple(payload[name])
        values["dependencies"] = tuple(
            CommitmentDependency.from_dict(item) for item in payload["dependencies"]
        )
        return cls(**values)


__all__ = ["CommitmentDependency", "ProofCommitment"]
