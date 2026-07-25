"""Deterministic PCF compilation from an explicit Batch 1 selection."""

from __future__ import annotations

import hashlib

from .canonical import ProofCommitmentFrontier, attach_canonical_form
from .contracts import (
    CANONICALIZATION_VERSION,
    FrontierSelectionProvenance,
    ProofDerivationGraph,
    canonical_json,
)
from .errors import PCFContractError, PCFNotCompiledError
from .history import FullCertificationHistory


def compile_explicit_pcf(
    history: FullCertificationHistory,
    selection: FrontierSelectionProvenance | None,
) -> ProofCommitmentFrontier:
    """Compile exactly the selected records; no relevance inference occurs in Batch 1."""

    if selection is None:
        raise PCFNotCompiledError("PCF_NOT_COMPILED: explicit frontier selection required")
    commitments = {item.commitment_id: item for item in history.proof_commitments}
    proof_nodes = {item.node_id: item for item in history.proof_derivation_graph.nodes}
    missing_commitments = set(selection.selected_commitment_ids) - set(commitments)
    missing_nodes = set(selection.selected_proof_node_ids) - set(proof_nodes)
    if missing_commitments or missing_nodes:
        raise PCFContractError(
            "frontier selection has dangling IDs: "
            f"commitments={sorted(missing_commitments)}, proof_nodes={sorted(missing_nodes)}"
        )
    relevant_commitments = tuple(
        commitments[item] for item in sorted(selection.selected_commitment_ids)
    )
    selected_nodes = tuple(proof_nodes[item] for item in sorted(selection.selected_proof_node_ids))
    selected_node_ids = set(selection.selected_proof_node_ids)
    roots = tuple(
        item for item in history.proof_derivation_graph.root_node_ids
        if item in selected_node_ids
    )
    if selected_nodes and not roots:
        dependent_ids = {
            dependency.node_id for node in selected_nodes for dependency in node.dependencies
        }
        roots = tuple(sorted(selected_node_ids - dependent_ids))
    proof_subgraph = ProofDerivationGraph(
        graph_id=f"PCF_SUBGRAPH_{history.proof_derivation_graph.graph_id}",
        nodes=selected_nodes,
        root_node_ids=roots,
    )
    release_projection = (
        history.release_contract.to_dict() if history.release_contract is not None else {}
    )
    seed = {
        "history_id": history.history_id,
        "selection": selection.to_dict(),
        "schema": history.schema_version,
    }
    pcf_id = f"PCF_{hashlib.sha256(canonical_json(seed).encode('utf-8')).hexdigest()[:24].upper()}"
    frontier = ProofCommitmentFrontier(
        pcf_id=pcf_id,
        observable_state_projection=history.current_observable_state,
        residual_plan_projection=history.residual_plan.to_dict(),
        relevant_commitments=relevant_commitments,
        relevant_proof_subgraph=proof_subgraph,
        release_contract_projection=release_projection,
        environment_interface=history.environment_interface,
        canonicalization_version=CANONICALIZATION_VERSION,
        canonical_form={},
        canonical_hash="",
        frontier_selection_provenance=selection,
    )
    return attach_canonical_form(frontier)


class PCFService:
    """Compatibility-oriented service facade with no persistence or model calls."""

    def compile(
        self,
        history: FullCertificationHistory,
        selection: FrontierSelectionProvenance | None,
    ) -> ProofCommitmentFrontier:
        return compile_explicit_pcf(history, selection)


__all__ = ["PCFService", "compile_explicit_pcf"]
