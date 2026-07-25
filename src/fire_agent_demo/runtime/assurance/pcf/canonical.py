"""Representation-invariant canonicalization for explicitly selected PCFs."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, replace
from typing import Any, Mapping

from .commitments import ProofCommitment
from .contracts import (
    CANONICALIZATION_VERSION,
    PCF_SCHEMA_VERSION,
    EnvironmentInterface,
    FrontierSelectionProvenance,
    JSONContract,
    ProofDerivationGraph,
    canonical_json,
    expect_fields,
    require_hash,
    require_id,
    require_json_object,
)
from .errors import PCFContractError


_SET_KEYS = frozenset(
    {
        "dependencies", "supporter_ids", "source_ids", "authority_ids",
        "human_approval_ids", "mutable_fields", "bound_fields", "consumed_fields",
        "discharged_fields", "future_readable_fields", "future_mutable_fields",
        "environment_assumptions", "selected_commitment_ids",
        "selected_proof_node_ids", "root_node_ids", "open_preconditions",
        "open_safety_obligations", "fallback_obligations", "progress_obligations",
        "deadline_obligations", "supporter_assignments", "causal_links",
        "executed_step_summary", "required_commitment_ids",
    }
)
_IGNORED_KEYS = frozenset(
    {
        "pcf_id", "canonical_form", "canonical_hash", "audit_log_position",
        "serialization_whitespace", "auxiliary_variable_name", "tseitin_variable_name",
    }
)
_FORBIDDEN_AUDIT_KEYS = frozenset(
    {"audit_log", "audit_entries", "audit_payload", "append_only_log", "audit_log_reference"}
)
_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z_][A-Za-z0-9_]*)")


def _replace_variables(value: Any, mapping: Mapping[str, str]) -> Any:
    if isinstance(value, str):
        if value in mapping:
            return mapping[value]
        return _TOKEN_RE.sub(lambda match: mapping.get(match.group(1), match.group(1)), value)
    if isinstance(value, Mapping):
        return {str(key): _replace_variables(item, mapping) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_replace_variables(item, mapping) for item in value]
    return value


def _strings_in_order(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, str):
        found.extend(match.group(1) for match in _TOKEN_RE.finditer(value))
    elif isinstance(value, Mapping):
        for key in sorted(value):
            found.extend(_strings_in_order(value[key]))
    elif isinstance(value, (tuple, list)):
        for item in value:
            found.extend(_strings_in_order(item))
    return found


def _normalize(value: Any, *, key: str | None = None) -> Any:
    if isinstance(value, JSONContract):
        value = value.to_dict()
    if isinstance(value, Mapping):
        result = {
            str(name): _normalize(item, key=str(name))
            for name, item in value.items()
            if name not in _IGNORED_KEYS
        }
        return {name: result[name] for name in sorted(result)}
    if isinstance(value, (tuple, list)):
        values = [_normalize(item) for item in value]
        if key in _SET_KEYS:
            values.sort(key=canonical_json)
        return values
    return value


def _contains_forbidden_audit_payload(value: Any) -> bool:
    if isinstance(value, Mapping):
        return bool(set(value) & _FORBIDDEN_AUDIT_KEYS) or any(
            _contains_forbidden_audit_payload(item) for item in value.values()
        )
    if isinstance(value, (tuple, list)):
        return any(_contains_forbidden_audit_payload(item) for item in value)
    return False


def _canonical_proof_graph(graph: ProofDerivationGraph) -> dict[str, Any]:
    node_map = {node.node_id: node for node in graph.nodes}
    memo: dict[str, str] = {}
    descriptors: dict[str, dict[str, Any]] = {}

    def signature(node_id: str) -> str:
        if node_id in memo:
            return memo[node_id]
        node = node_map[node_id]
        payload = node.payload
        declared = set(node.local_variables)
        for name in ("auxiliary_variables", "tseitin_variables"):
            values = payload.get(name, ())
            if isinstance(values, (tuple, list)):
                declared.update(str(item) for item in values)
        order = [item for item in _strings_in_order(payload) if item in declared]
        order.extend(sorted(declared - set(order)))
        unique_order = list(dict.fromkeys(order))
        variable_map = {name: f"v{index}" for index, name in enumerate(unique_order)}
        normalized_payload = _normalize(_replace_variables(payload, variable_map))
        dependency_records = sorted(
            (
                {"dependency_type": item.dependency_type.value,
                 "node_signature": signature(item.node_id)}
                for item in node.dependencies
            ),
            key=canonical_json,
        )
        base = {
            "node_type": node.node_type.value,
            "subject_id": node.subject_id,
            "dependencies": dependency_records,
            "supporter_ids": sorted(node.supporter_ids),
            "source_ids": sorted(node.source_ids),
            "authority_ids": sorted(node.authority_ids),
            "human_approval_ids": sorted(node.human_approval_ids),
            "release_episode_id": node.release_episode_id,
            "local_variables": [f"v{index}" for index in range(len(unique_order))],
            "payload": normalized_payload,
        }
        digest = hashlib.sha256(canonical_json(base).encode("utf-8")).hexdigest()
        memo[node_id] = digest
        descriptors[digest] = base
        return digest

    for node_id in sorted(node_map):
        signature(node_id)
    nodes = [
        {"canonical_node_id": f"proof:{digest}", **descriptors[digest]}
        for digest in sorted(descriptors)
    ]
    return {
        "nodes": nodes,
        "root_node_ids": sorted(f"proof:{signature(node_id)}" for node_id in graph.root_node_ids),
        "schema_version": graph.schema_version,
    }


@dataclass(frozen=True, slots=True)
class ProofCommitmentFrontier(JSONContract):
    pcf_id: str
    observable_state_projection: dict[str, Any]
    residual_plan_projection: dict[str, Any]
    relevant_commitments: tuple[ProofCommitment, ...]
    relevant_proof_subgraph: ProofDerivationGraph
    release_contract_projection: dict[str, Any]
    environment_interface: EnvironmentInterface
    canonicalization_version: str
    canonical_form: dict[str, Any]
    canonical_hash: str
    frontier_selection_provenance: FrontierSelectionProvenance
    schema_version: str = PCF_SCHEMA_VERSION

    def __post_init__(self) -> None:
        require_id(self.pcf_id, "ProofCommitmentFrontier.pcf_id")
        for name in (
            "observable_state_projection", "residual_plan_projection",
            "release_contract_projection", "canonical_form",
        ):
            require_json_object(getattr(self, name), f"ProofCommitmentFrontier.{name}")
        if self.canonicalization_version != CANONICALIZATION_VERSION:
            raise PCFContractError("unsupported canonicalization version")
        if self.schema_version != PCF_SCHEMA_VERSION:
            raise PCFContractError("unsupported PCF schema")
        if any(item.lifecycle is None for item in self.relevant_commitments):
            raise PCFContractError("PCF cannot contain a commitment with unknown lifecycle")
        commitment_ids = {item.commitment_id for item in self.relevant_commitments}
        proof_ids = {item.node_id for item in self.relevant_proof_subgraph.nodes}
        selection = self.frontier_selection_provenance
        if set(selection.selected_commitment_ids) != commitment_ids:
            raise PCFContractError("selection and relevant commitment IDs differ")
        if set(selection.selected_proof_node_ids) != proof_ids:
            raise PCFContractError("selection and relevant proof node IDs differ")
        if any(_contains_forbidden_audit_payload(value) for value in (
            self.observable_state_projection, self.residual_plan_projection,
            self.release_contract_projection,
        )):
            raise PCFContractError("full audit-log material is forbidden in PCF")
        if bool(self.canonical_form) != bool(self.canonical_hash):
            raise PCFContractError("canonical form and hash must be supplied together")
        if self.canonical_hash:
            require_hash(self.canonical_hash, "ProofCommitmentFrontier.canonical_hash")
            expected_form = canonicalize_pcf(replace(self, canonical_form={}, canonical_hash=""))
            if self.canonical_form != expected_form:
                raise PCFContractError("stored canonical form does not match PCF")
            if self.canonical_hash != canonical_pcf_hash(expected_form):
                raise PCFContractError("stored canonical hash does not match PCF")

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ProofCommitmentFrontier":
        expect_fields(payload, set(cls.__dataclass_fields__), "ProofCommitmentFrontier")
        return cls(
            pcf_id=payload["pcf_id"],
            observable_state_projection=dict(payload["observable_state_projection"]),
            residual_plan_projection=dict(payload["residual_plan_projection"]),
            relevant_commitments=tuple(ProofCommitment.from_dict(item) for item in payload["relevant_commitments"]),
            relevant_proof_subgraph=ProofDerivationGraph.from_dict(payload["relevant_proof_subgraph"]),
            release_contract_projection=dict(payload["release_contract_projection"]),
            environment_interface=EnvironmentInterface.from_dict(payload["environment_interface"]),
            canonicalization_version=payload["canonicalization_version"],
            canonical_form=dict(payload["canonical_form"]),
            canonical_hash=payload["canonical_hash"],
            frontier_selection_provenance=FrontierSelectionProvenance.from_dict(payload["frontier_selection_provenance"]),
            schema_version=payload["schema_version"],
        )


def canonicalize_pcf(frontier: ProofCommitmentFrontier | Mapping[str, Any]) -> dict[str, Any]:
    """Return the v1 canonical semantic form; applying it twice is idempotent."""

    if isinstance(frontier, Mapping):
        if set(frontier) == {
            "canonicalization_version", "observable_state_projection",
            "residual_plan_projection", "relevant_commitments",
            "relevant_proof_subgraph", "release_contract_projection",
            "environment_interface", "frontier_selection_provenance", "schema_version",
        } and frontier.get("canonicalization_version") == CANONICALIZATION_VERSION:
            return _normalize(frontier)
        frontier = ProofCommitmentFrontier.from_dict(frontier)
    proof_form = _canonical_proof_graph(frontier.relevant_proof_subgraph)
    selection_form = frontier.frontier_selection_provenance.to_dict()
    selection_form["selected_proof_node_ids"] = sorted(
        item["canonical_node_id"] for item in proof_form["nodes"]
    )
    form = {
        "canonicalization_version": CANONICALIZATION_VERSION,
        "observable_state_projection": _normalize(frontier.observable_state_projection),
        "residual_plan_projection": _normalize(frontier.residual_plan_projection),
        "relevant_commitments": _normalize(frontier.relevant_commitments, key="relevant_commitments"),
        "relevant_proof_subgraph": proof_form,
        "release_contract_projection": _normalize(frontier.release_contract_projection),
        "environment_interface": _normalize(frontier.environment_interface),
        "frontier_selection_provenance": _normalize(selection_form),
        "schema_version": frontier.schema_version,
    }
    form["relevant_commitments"].sort(key=canonical_json)
    return _normalize(form)


def canonical_pcf_hash(frontier: ProofCommitmentFrontier | Mapping[str, Any]) -> str:
    form = canonicalize_pcf(frontier)
    return hashlib.sha256(canonical_json(form).encode("utf-8")).hexdigest()


def attach_canonical_form(frontier: ProofCommitmentFrontier) -> ProofCommitmentFrontier:
    form = canonicalize_pcf(frontier)
    digest = canonical_pcf_hash(form)
    return replace(frontier, canonical_form=form, canonical_hash=digest)


def pcf_from_json(value: str) -> ProofCommitmentFrontier:
    try:
        payload = json.loads(value)
    except json.JSONDecodeError as exc:
        raise PCFContractError("invalid PCF JSON") from exc
    if not isinstance(payload, dict):
        raise PCFContractError("PCF JSON root must be an object")
    return ProofCommitmentFrontier.from_dict(payload)


__all__ = [
    "ProofCommitmentFrontier", "attach_canonical_form", "canonical_pcf_hash",
    "canonicalize_pcf", "pcf_from_json",
]
