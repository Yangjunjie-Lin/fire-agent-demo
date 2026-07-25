"""Full certification history representation and cross-reference validation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .commitments import ProofCommitment
from .contracts import (
    HISTORY_SCHEMA_VERSION,
    AuditLogReference,
    EnvironmentInterface,
    JSONContract,
    ProofDerivationGraph,
    ReleaseContract,
    ReleaseEpisode,
    ResidualPlan,
    expect_fields,
    require_id,
    require_json_object,
    require_unique_ids,
)
from .errors import PCFContractError
from .enums import SupporterType


_AUDIT_PAYLOAD_KEYS = frozenset(
    {"audit_log", "audit_entries", "audit_payload", "append_only_log"}
)


def _contains_audit_payload(value: Any) -> bool:
    if isinstance(value, Mapping):
        return bool(set(value) & _AUDIT_PAYLOAD_KEYS) or any(
            _contains_audit_payload(item) for item in value.values()
        )
    if isinstance(value, (tuple, list)):
        return any(_contains_audit_payload(item) for item in value)
    return False


@dataclass(frozen=True, slots=True)
class FullCertificationHistory(JSONContract):
    history_id: str
    current_observable_state: dict[str, Any]
    residual_plan: ResidualPlan
    proof_derivation_graph: ProofDerivationGraph
    proof_commitments: tuple[ProofCommitment, ...]
    release_contract: ReleaseContract | None
    current_release_episode: ReleaseEpisode | None
    audit_log_reference: AuditLogReference
    environment_interface: EnvironmentInterface
    history_version: int
    schema_version: str = HISTORY_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "proof_commitments",
            tuple(sorted(self.proof_commitments, key=lambda item: item.commitment_id)),
        )
        require_id(self.history_id, "FullCertificationHistory.history_id")
        require_json_object(
            self.current_observable_state,
            "FullCertificationHistory.current_observable_state",
        )
        if _contains_audit_payload(
            {
                "observable": self.current_observable_state,
                "residual": self.residual_plan.to_dict(),
                "proof": self.proof_derivation_graph.to_dict(),
                "release": self.release_contract.to_dict()
                if self.release_contract is not None
                else None,
            }
        ):
            raise PCFContractError(
                "full append-only audit-log payload is forbidden; use audit_log_reference"
            )
        if not isinstance(self.history_version, int) or self.history_version < 1:
            raise PCFContractError("history_version must be positive")
        if self.schema_version != HISTORY_SCHEMA_VERSION:
            raise PCFContractError("unsupported full certification history schema")
        commitment_ids = tuple(item.commitment_id for item in self.proof_commitments)
        require_unique_ids(commitment_ids, "FullCertificationHistory.proof_commitments")
        known_commitments = set(commitment_ids)
        proof_nodes = {item.node_id for item in self.proof_derivation_graph.nodes}
        for commitment in self.proof_commitments:
            for dependency in commitment.dependencies:
                if (dependency.target_commitment_id is not None
                        and dependency.target_commitment_id not in known_commitments):
                    raise PCFContractError("commitment has dangling commitment dependency")
                if (dependency.target_proof_node_id is not None
                        and dependency.target_proof_node_id not in proof_nodes):
                    raise PCFContractError("commitment has dangling proof dependency")
        for obligation in self.residual_plan.all_obligations:
            if not set(obligation.required_commitment_ids) <= known_commitments:
                raise PCFContractError("residual obligation has dangling commitment")
        plan_step_ids = {
            item.step_id for item in self.residual_plan.remaining_steps
        } | {item.step_id for item in self.residual_plan.executed_step_summary}
        for summary in self.residual_plan.executed_step_summary:
            if not set(summary.still_relevant_commitment_ids) <= known_commitments:
                raise PCFContractError("executed summary has dangling commitment")
        for obligation in self.residual_plan.all_obligations:
            if obligation.subject_step_id is not None and obligation.subject_step_id not in plan_step_ids:
                raise PCFContractError("residual obligation has a dangling subject step")
        for assignment in self.residual_plan.supporter_assignments:
            if assignment.supporter_type is SupporterType.PLAN_STEP:
                known = plan_step_ids
            elif assignment.supporter_type is SupporterType.PROOF_NODE:
                known = proof_nodes
            elif assignment.supporter_type is SupporterType.COMMITMENT:
                known = known_commitments
            else:
                if assignment.source_id is None:
                    raise PCFContractError(
                        "evidence supporter assignment requires explicit source_id"
                    )
                continue
            if assignment.supporter_id not in known:
                raise PCFContractError("supporter assignment has a dangling supporter")
        if self.release_contract is not None and self.current_release_episode is not None:
            if self.release_contract.release_episode_id != self.current_release_episode.release_episode_id:
                raise PCFContractError("release contract and current episode identity mismatch")
        episode_id = self.residual_plan.release_episode_id
        if episode_id is not None and self.current_release_episode is not None:
            if episode_id != self.current_release_episode.release_episode_id:
                raise PCFContractError("residual plan references another release episode")
        referenced_episodes = {
            item
            for item in (
                *(commitment.release_episode_id for commitment in self.proof_commitments),
                *(node.release_episode_id for node in self.proof_derivation_graph.nodes),
            )
            if item is not None
        }
        if referenced_episodes:
            if self.current_release_episode is None:
                raise PCFContractError("release episode reference is dangling")
            if referenced_episodes != {self.current_release_episode.release_episode_id}:
                raise PCFContractError("history contains a cross-episode dangling reference")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FullCertificationHistory":
        expect_fields(payload, set(cls.__dataclass_fields__), "FullCertificationHistory")
        return cls(
            history_id=payload["history_id"],
            current_observable_state=dict(payload["current_observable_state"]),
            residual_plan=ResidualPlan.from_dict(payload["residual_plan"]),
            proof_derivation_graph=ProofDerivationGraph.from_dict(payload["proof_derivation_graph"]),
            proof_commitments=tuple(ProofCommitment.from_dict(item) for item in payload["proof_commitments"]),
            release_contract=(ReleaseContract.from_dict(payload["release_contract"])
                              if payload["release_contract"] is not None else None),
            current_release_episode=(ReleaseEpisode.from_dict(payload["current_release_episode"])
                                     if payload["current_release_episode"] is not None else None),
            audit_log_reference=AuditLogReference.from_dict(payload["audit_log_reference"]),
            environment_interface=EnvironmentInterface.from_dict(payload["environment_interface"]),
            history_version=payload["history_version"],
            schema_version=payload["schema_version"],
        )


__all__ = ["FullCertificationHistory"]
