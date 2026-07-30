from __future__ import annotations

import pytest

from fire_agent_demo.runtime.assurance.pcf import (
    AuditLogReference,
    CommitmentLifecycle,
    CommitmentType,
    EnvironmentInterface,
    EpisodeStatus,
    FrontierSelectionProvenance,
    FrontierSelectionSource,
    FullCertificationHistory,
    HandoffStatus,
    InterfaceCompleteness,
    ObligationType,
    ProofCommitment,
    ProofDependency,
    ProofDependencyType,
    ProofDerivationGraph,
    ProofDerivationNode,
    ProofNodeType,
    ReleaseContract,
    ReleaseEpisode,
    ResidualPlan,
    ResidualStep,
    TypedObligation,
    compile_explicit_pcf,
)


T0 = "2026-01-02T03:04:05+00:00"
HASH_A = "a" * 64
HASH_B = "b" * 64


def make_commitment(**changes):
    values = {
        "commitment_id": "COMMIT_SUPPORT",
        "commitment_type": CommitmentType.CAUSAL_SUPPORT,
        "subject_id": "STEP_1",
        "supporter_id": "SUPPORTER_A",
        "source_id": "EVIDENCE_SOURCE_A",
        "authority_id": "AUTHORITY_A",
        "human_approval_id": "APPROVAL_A",
        "release_episode_id": "EPISODE_A",
        "lifecycle": CommitmentLifecycle.BOUND,
        "mutable_fields": (),
        "bound_fields": ("support_binding", "dispatch_permission"),
        "consumed_fields": (),
        "discharged_fields": (),
        "future_readable_fields": ("support_binding", "dispatch_permission"),
        "future_mutable_fields": (),
        "dependencies": (),
        "valid_from": T0,
        "valid_until": None,
        "provenance_hash": HASH_A,
    }
    values.update(changes)
    return ProofCommitment(**values)


def make_graph(*, first_id="tmp_17", second_id="tmp_99", variable="x"):
    first = ProofDerivationNode(
        node_id=first_id,
        node_type=ProofNodeType.FACT,
        subject_id="EVIDENCE_SUBJECT",
        dependencies=(),
        supporter_ids=("SUPPORTER_A",),
        source_ids=("EVIDENCE_SOURCE_A",),
        authority_ids=("AUTHORITY_A",),
        human_approval_ids=("APPROVAL_A",),
        release_episode_id="EPISODE_A",
        local_variables=(variable,),
        payload={"term": {"predicate": "safe", "arguments": [variable]}},
    )
    second = ProofDerivationNode(
        node_id=second_id,
        node_type=ProofNodeType.INFERENCE,
        subject_id="STEP_1",
        dependencies=(ProofDependency(ProofDependencyType.PREMISE, first_id),),
        supporter_ids=("SUPPORTER_A",),
        source_ids=("EVIDENCE_SOURCE_A",),
        authority_ids=("AUTHORITY_A",),
        human_approval_ids=("APPROVAL_A",),
        release_episode_id="EPISODE_A",
        local_variables=(),
        payload={"rule": "safe_implies_releasable"},
    )
    return ProofDerivationGraph(
        graph_id="PROOF_GRAPH_A",
        nodes=(second, first),
        root_node_ids=(second_id,),
    )


def make_history(**changes):
    commitment = changes.pop("commitment", make_commitment())
    graph = changes.pop("graph", make_graph())
    residual = ResidualPlan(
        plan_id="PLAN_A",
        plan_version_id="PLAN_VERSION_A",
        release_episode_id="EPISODE_A",
        remaining_steps=(ResidualStep("STEP_1", "ACTION_1", 0, "PENDING", {}, (), ()),),
        executed_step_summary=(),
        causal_links=(),
        supporter_assignments=(),
        open_preconditions=(
            TypedObligation(
                "OBLIGATION_A", ObligationType.PRECONDITION, "STEP_1",
                (commitment.commitment_id,), None,
            ),
        ),
        open_safety_obligations=(),
        fallback_obligations=(),
        progress_obligations=(),
        deadline_obligations=(),
    )
    release_contract = ReleaseContract(
        contract_id="RELEASE_CONTRACT_A",
        release_episode_id="EPISODE_A",
        parent_episode_id=None,
        mission_contract={"mission": "case-study"},
        fallback_contract={"fallback": "safe_block"},
        environment_assumptions=("fully_observable",),
        dispatch_token_version="DISPATCH_V1",
        episode_status=EpisodeStatus.OPEN,
        handoff_status=HandoffStatus.NONE,
        started_at=T0,
        closed_at=None,
    )
    episode = ReleaseEpisode(
        release_episode_id="EPISODE_A",
        parent_episode_id=None,
        episode_status=EpisodeStatus.OPEN,
        handoff_status=HandoffStatus.NONE,
        started_at=T0,
        closed_at=None,
    )
    values = {
        "history_id": "HISTORY_A",
        "current_observable_state": {"temperature": 30, "alarm": False},
        "residual_plan": residual,
        "proof_derivation_graph": graph,
        "proof_commitments": (commitment,),
        "release_contract": release_contract,
        "current_release_episode": episode,
        "audit_log_reference": AuditLogReference("AUDIT_A", HASH_B, 0, 3, "artifact:audit/A"),
        "environment_interface": EnvironmentInterface(
            "ENV_A", ("temperature", "smoke"), ("observation_status",),
            "observation-v1", "mutation-v1", InterfaceCompleteness.COMPLETE,
        ),
        "history_version": 1,
    }
    values.update(changes)
    return FullCertificationHistory(**values)


def selection_for(history):
    return FrontierSelectionProvenance(
        source=FrontierSelectionSource.EXPLICIT_FIXTURE,
        specification_id="FIXTURE_SELECTION_A",
        selected_commitment_ids=tuple(item.commitment_id for item in history.proof_commitments),
        selected_proof_node_ids=tuple(item.node_id for item in history.proof_derivation_graph.nodes),
        rationale="Batch 1 explicit test fixture",
    )


def make_frontier(history=None):
    history = history or make_history()
    return compile_explicit_pcf(history, selection_for(history))


@pytest.fixture
def history():
    return make_history()


@pytest.fixture
def frontier(history):
    return make_frontier(history)
