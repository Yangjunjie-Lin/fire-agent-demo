"""Conservative compatibility adapters from current ACTAH structures."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from typing import Any, Generic, Mapping, Sequence, TypeVar

from .commitments import ProofCommitment
from .contracts import (
    AuditLogReference,
    CausalLink,
    EnvironmentInterface,
    ExecutedStepSummary,
    ProofDependency,
    ProofDerivationGraph,
    ProofDerivationNode,
    ReleaseContract,
    ReleaseEpisode,
    ResidualPlan,
    ResidualStep,
    canonical_json,
)
from .enums import (
    CommitmentType,
    InterfaceCompleteness,
    MappingStatus,
    ProofDependencyType,
    ProofNodeType,
)
from .history import FullCertificationHistory
from .errors import PCFContractError


ADAPTER_VERSION = "a-cham-v13-actah-adapter-v1"
T = TypeVar("T")


def _dict(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if hasattr(value, "to_dict"):
        value = value.to_dict()
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def _hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class AdapterMappingResult(Generic[T]):
    mapped_object: T
    mapping_status: MappingStatus
    mapped_fields: tuple[str, ...]
    unknown_fields: tuple[str, ...]
    unsupported_fields: tuple[str, ...]
    source_object_ids: tuple[str, ...]
    adapter_version: str = ADAPTER_VERSION

    def to_dict(self) -> dict[str, Any]:
        value = self.mapped_object
        if isinstance(value, tuple):
            mapped = [item.to_dict() if hasattr(item, "to_dict") else item for item in value]
        else:
            mapped = value.to_dict() if hasattr(value, "to_dict") else value
        return {
            "mapped_object": mapped,
            "mapping_status": self.mapping_status.value,
            "mapped_fields": list(self.mapped_fields),
            "unknown_fields": list(self.unknown_fields),
            "unsupported_fields": list(self.unsupported_fields),
            "source_object_ids": list(self.source_object_ids),
            "adapter_version": self.adapter_version,
        }


def adapt_plan_version_to_residual_plan(
    plan_version: Any, *, release_episode_id: str | None = None
) -> AdapterMappingResult[ResidualPlan]:
    payload = _dict(plan_version)
    completed = {str(item) for item in payload.get("completed_step_ids", ())}
    remaining: list[ResidualStep] = []
    executed: list[ExecutedStepSummary] = []
    links: list[CausalLink] = []
    for index, raw_step in enumerate(payload.get("plan_steps", ())):
        step = _dict(raw_step)
        step_id = str(step.get("step_id") or "")
        action_id = str(step.get("action_id") or "")
        if step_id in completed:
            executed.append(
                ExecutedStepSummary(
                    step_id=step_id,
                    action_id=action_id,
                    future_relevance=("completed_prefix_preservation",),
                    still_relevant_commitment_ids=(),
                )
            )
        else:
            remaining.append(
                ResidualStep(
                    step_id=step_id,
                    action_id=action_id,
                    ordinal=int(step.get("ordinal", index)),
                    status=str(step.get("status") or "UNKNOWN"),
                    parameters=_dict(step.get("parameters")),
                    predecessor_step_ids=tuple(
                        sorted(str(item) for item in step.get("predecessor_step_ids", ()))
                    ),
                    dependency_step_ids=tuple(
                        sorted(str(item) for item in step.get("dependency_step_ids", ()))
                    ),
                )
            )
        for relation, key in (("predecessor", "predecessor_step_ids"),
                              ("dependency", "dependency_step_ids")):
            for supporter in step.get(key, ()):
                supporter_id = str(supporter)
                core = {"supporter": supporter_id, "consumer": step_id, "relation": relation}
                links.append(
                    CausalLink(
                        causal_link_id=f"CAUSAL_{_hash(core)[:24].upper()}",
                        supporter_step_id=supporter_id,
                        consumer_step_id=step_id,
                        condition_id=f"{relation}:{supporter_id}:{step_id}",
                        supporter_id=supporter_id,
                    )
                )
    residual = ResidualPlan(
        plan_id=str(payload.get("plan_id") or ""),
        plan_version_id=str(payload.get("plan_version_id") or ""),
        release_episode_id=release_episode_id,
        remaining_steps=tuple(sorted(remaining, key=lambda item: item.ordinal)),
        executed_step_summary=tuple(sorted(executed, key=lambda item: item.step_id)),
        causal_links=tuple(sorted(links, key=lambda item: item.causal_link_id)),
        supporter_assignments=(),
        open_preconditions=(),
        open_safety_obligations=(),
        fallback_obligations=(),
        progress_obligations=(),
        deadline_obligations=(),
    )
    unknown = [
        "supporter_assignments", "open_safety_obligations", "fallback_obligations",
        "progress_obligations", "deadline_obligations",
    ]
    if release_episode_id is None:
        unknown.append("release_episode_id")
    return AdapterMappingResult(
        mapped_object=residual,
        mapping_status=MappingStatus.PARTIAL,
        mapped_fields=("plan_id", "plan_version_id", "remaining_steps",
                       "executed_step_summary", "causal_links"),
        unknown_fields=tuple(sorted(unknown)),
        unsupported_fields=("full_execution_log",),
        source_object_ids=(residual.plan_version_id,),
    )


def _explicit_approval_id(payload: Mapping[str, Any]) -> str | None:
    for key in ("human_approval_id", "approval_id", "hitl_approval_id", "receipt_id"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value
    for value in payload.values():
        if isinstance(value, Mapping):
            found = _explicit_approval_id(value)
            if found:
                return found
    return None


def adapt_assurance_certificates_to_commitments(
    certificates: Sequence[Any],
) -> AdapterMappingResult[tuple[ProofCommitment, ...]]:
    commitments: list[ProofCommitment] = []
    source_ids: list[str] = []
    unknown: set[str] = set()
    for certificate in certificates:
        payload = _dict(certificate)
        certificate_id = str(payload.get("certificate_id") or "")
        source_ids.append(certificate_id)
        proof = _dict(payload.get("proof_payload"))
        provenance = _dict(payload.get("provenance"))
        evidence_source_id = proof.get("evidence_source_id") or provenance.get("source_id")
        release_episode_id = _dict(payload.get("metadata")).get("release_episode_id")
        approval_id = _explicit_approval_id(proof)
        subject_id = payload.get("action_id") or payload.get("plan_step_id") or payload.get("plan_id")
        commitment_type = (
            CommitmentType.EVIDENCE_SUPPORT
            if payload.get("certificate_type") == "ACTION"
            else CommitmentType.RELEASE_ASSUMPTION
        )
        commitments.append(
            ProofCommitment(
                commitment_id=f"PCF_COMMITMENT_{_hash({'certificate_id': certificate_id})[:24].upper()}",
                commitment_type=commitment_type,
                subject_id=str(subject_id or ""),
                supporter_id=None,
                source_id=str(evidence_source_id) if evidence_source_id else None,
                authority_id=str(payload.get("issued_by")) if payload.get("issued_by") else None,
                human_approval_id=approval_id,
                release_episode_id=str(release_episode_id) if release_episode_id else None,
                lifecycle=None,
                mutable_fields=(), bound_fields=(), consumed_fields=(), discharged_fields=(),
                future_readable_fields=(), future_mutable_fields=(), dependencies=(),
                valid_from=str(payload.get("valid_from") or payload.get("created_at") or ""),
                valid_until=payload.get("valid_until"),
                provenance_hash=str(payload.get("certificate_hash") or _hash(payload)),
            )
        )
        unknown.add(f"commitment_lifecycle:{certificate_id}")
        if evidence_source_id is None:
            unknown.add(f"evidence_source_id:{certificate_id}")
        if approval_id is None:
            unknown.add(f"human_approval_id:{certificate_id}")
        if release_episode_id is None:
            unknown.add(f"release_episode_id:{certificate_id}")
        unknown.add(f"supporter_id:{certificate_id}")
    return AdapterMappingResult(
        mapped_object=tuple(sorted(commitments, key=lambda item: item.commitment_id)),
        mapping_status=MappingStatus.PARTIAL,
        mapped_fields=("commitment_id", "commitment_type", "subject_id", "authority_id",
                       "valid_from", "valid_until", "provenance_hash"),
        unknown_fields=tuple(sorted(unknown)),
        unsupported_fields=("CertificateLifecycleStatus_as_CommitmentLifecycle",),
        source_object_ids=tuple(sorted(source_ids)),
    )


def adapt_a_cham_context_to_release_contract(
    runtime_context: Any,
) -> AdapterMappingResult[ReleaseContract | None]:
    confirmation = _dict(_field(runtime_context, "confirmation_context"))
    episode_id = confirmation.get("release_episode_id")
    dispatch_version = confirmation.get("dispatch_token_version")
    contract_id = confirmation.get("release_contract_id")
    if not all(isinstance(value, str) and value.strip()
               for value in (episode_id, dispatch_version, contract_id)):
        return AdapterMappingResult(
            mapped_object=None,
            mapping_status=MappingStatus.UNSUPPORTED,
            mapped_fields=(),
            unknown_fields=("release_contract_id", "release_episode_id",
                            "dispatch_token_version", "mission_contract",
                            "fallback_contract", "episode_status", "handoff_status"),
            unsupported_fields=("implicit_release_episode_inference",),
            source_object_ids=(),
        )
    contract = ReleaseContract(
        contract_id=contract_id,
        release_episode_id=episode_id,
        parent_episode_id=confirmation.get("parent_episode_id"),
        mission_contract=_dict(confirmation.get("mission_contract")),
        fallback_contract=_dict(confirmation.get("fallback_contract")),
        environment_assumptions=tuple(sorted(str(item) for item in confirmation.get("environment_assumptions", ()))),
        dispatch_token_version=dispatch_version,
        episode_status=str(confirmation.get("episode_status") or "UNKNOWN"),
        handoff_status=str(confirmation.get("handoff_status") or "UNKNOWN"),
        started_at=str(confirmation.get("started_at") or _field(runtime_context, "at_time") or ""),
        closed_at=confirmation.get("closed_at"),
    )
    return AdapterMappingResult(
        mapped_object=contract,
        mapping_status=MappingStatus.PARTIAL,
        mapped_fields=tuple(contract.to_dict()),
        unknown_fields=(),
        unsupported_fields=("handoff_solution",),
        source_object_ids=(contract.contract_id, contract.release_episode_id),
    )


def _adapt_actah_graph(graph: Any) -> tuple[ProofDerivationGraph, bool]:
    incoming: dict[str, list[ProofDependency]] = {}
    incoming_relations: dict[str, list[dict[str, Any]]] = {}
    nodes = tuple(getattr(graph, "nodes", ()))
    for edge in getattr(graph, "hyperedges", ()):
        for target in edge.target_node_ids:
            incoming.setdefault(target, []).extend(
                ProofDependency(ProofDependencyType.SUPPORT, source)
                for source in edge.source_node_ids
            )
            incoming_relations.setdefault(target, []).append(
                {
                    "relation_type": edge.relation_type.value,
                    "logical_operator": edge.logical_operator.value,
                    "source_node_ids": sorted(edge.source_node_ids),
                    "source_record_ids": sorted(edge.source_record_ids),
                }
            )
    type_map = {
        "ASSURANCE_CERTIFICATE": ProofNodeType.CERTIFICATE,
        "SAFETY_OBLIGATION": ProofNodeType.OBLIGATION,
        "RELEASE_OBLIGATION": ProofNodeType.RELEASE,
        "RULE": ProofNodeType.INFERENCE,
    }
    proof_nodes = []
    for node in nodes:
        node_type = str(getattr(getattr(node, "node_type", None), "value", "FACT"))
        canonical_source_id = getattr(node, "canonical_source_id", None)
        authority_identity = getattr(node, "payload", {}).get("authority_id")
        source_identity = canonical_source_id if node_type == "EVIDENCE" else None
        approval_identity = canonical_source_id if node_type == "HUMAN_CONFIRMATION" else None
        proof_nodes.append(
            ProofDerivationNode(
                node_id=node.node_id,
                node_type=type_map.get(node_type, ProofNodeType.FACT),
                subject_id=str(canonical_source_id or node.node_id),
                dependencies=tuple(
                    ProofDependency(dependency_type, dependency_node_id)
                    for dependency_type, dependency_node_id in sorted({
                        (item.dependency_type, item.node_id)
                        for item in incoming.get(node.node_id, ())
                    }, key=lambda item: (item[0].value, item[1]))
                ),
                supporter_ids=tuple(sorted({
                    str(getattr(graph.node_map.get(dep.node_id), "canonical_source_id", None) or dep.node_id)
                    for dep in incoming.get(node.node_id, ())
                })),
                source_ids=(str(source_identity),) if source_identity else (),
                authority_ids=(str(authority_identity),) if authority_identity else (),
                human_approval_ids=(str(approval_identity),) if approval_identity else (),
                release_episode_id=None,
                local_variables=(),
                payload={
                    "actah_node_type": node_type,
                    "status": node.status.value,
                    "is_hard": node.is_hard,
                    "source_version": node.source_version,
                    "payload": node.payload,
                    "actah_incoming_relations": sorted(
                        incoming_relations.get(node.node_id, ()), key=canonical_json
                    ),
                },
            )
        )
    depended_on = {item.node_id for values in incoming.values() for item in values}
    roots = tuple(sorted(node.node_id for node in proof_nodes if node.node_id not in depended_on))
    if not roots and proof_nodes:
        roots = (sorted(node.node_id for node in proof_nodes)[-1],)
    ordered_nodes = tuple(sorted(proof_nodes, key=lambda item: item.node_id))
    try:
        result = ProofDerivationGraph(
            graph_id=str(getattr(graph, "graph_id", "")),
            nodes=ordered_nodes,
            root_node_ids=roots,
        )
        return result, False
    except PCFContractError as exc:
        if "acyclic" not in str(exc):
            raise
        fact_nodes = tuple(replace(item, dependencies=()) for item in ordered_nodes)
        return ProofDerivationGraph(
            graph_id=str(getattr(graph, "graph_id", "")),
            nodes=fact_nodes,
            root_node_ids=tuple(item.node_id for item in fact_nodes),
        ), True


def adapt_current_actah_to_full_history(
    *,
    plan_version: Any,
    actah_graph: Any,
    certificates: Sequence[Any],
    runtime_context: Any,
    audit_log_reference: AuditLogReference,
    release_contract: ReleaseContract | None = None,
    release_episode: ReleaseEpisode | None = None,
    environment_interface: EnvironmentInterface | None = None,
) -> AdapterMappingResult[FullCertificationHistory]:
    release_result = adapt_a_cham_context_to_release_contract(runtime_context)
    selected_contract = release_contract or release_result.mapped_object
    selected_episode = release_episode
    if selected_episode is None and selected_contract is not None:
        selected_episode = ReleaseEpisode(
            release_episode_id=selected_contract.release_episode_id,
            parent_episode_id=selected_contract.parent_episode_id,
            episode_status=selected_contract.episode_status,
            handoff_status=selected_contract.handoff_status,
            started_at=selected_contract.started_at,
            closed_at=selected_contract.closed_at,
        )
    residual_result = adapt_plan_version_to_residual_plan(
        plan_version,
        release_episode_id=(selected_episode.release_episode_id if selected_episode else None),
    )
    commitment_result = adapt_assurance_certificates_to_commitments(certificates)
    state = _dict(_field(runtime_context, "state_snapshot"))
    interface = environment_interface or EnvironmentInterface(
        interface_id="ACTAH_RUNTIME_CONTEXT_INTERFACE",
        future_readable_fields=(),
        future_mutable_fields=(),
        observation_schema_version="UNKNOWN",
        mutation_schema_version="UNKNOWN",
        completeness=InterfaceCompleteness.INCOMPLETE,
    )
    plan_payload = _dict(plan_version)
    graph, graph_flattened = _adapt_actah_graph(actah_graph)
    source_ids = (
        str(plan_payload.get("plan_version_id")),
        str(getattr(actah_graph, "graph_id", "")),
        *(item.commitment_id for item in commitment_result.mapped_object),
    )
    history = FullCertificationHistory(
        history_id=f"FCH_{_hash({'sources': source_ids, 'audit': audit_log_reference.log_hash})[:24].upper()}",
        current_observable_state=state,
        residual_plan=residual_result.mapped_object,
        proof_derivation_graph=graph,
        proof_commitments=commitment_result.mapped_object,
        release_contract=selected_contract,
        current_release_episode=selected_episode,
        audit_log_reference=audit_log_reference,
        environment_interface=interface,
        history_version=1,
    )
    unknown = set(residual_result.unknown_fields) | set(commitment_result.unknown_fields)
    if selected_contract is None:
        unknown.update(("release_contract", "current_release_episode"))
    if environment_interface is None:
        unknown.add("environment_interface")
    if graph_flattened:
        unknown.add("proof_derivation_dag_semantics")
    return AdapterMappingResult(
        mapped_object=history,
        mapping_status=MappingStatus.PARTIAL,
        mapped_fields=("history_id", "current_observable_state", "residual_plan",
                       "proof_derivation_graph", "proof_commitments",
                       "audit_log_reference"),
        unknown_fields=tuple(sorted(unknown)),
        unsupported_fields=("full_append_only_audit_log", "future_continuation_language"),
        source_object_ids=tuple(sorted(item for item in source_ids if item)),
    )


__all__ = [
    "ADAPTER_VERSION", "AdapterMappingResult", "adapt_a_cham_context_to_release_contract",
    "adapt_assurance_certificates_to_commitments", "adapt_current_actah_to_full_history",
    "adapt_plan_version_to_residual_plan",
]
