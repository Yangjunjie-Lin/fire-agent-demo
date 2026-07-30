from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.pcf import (
    CommitmentLifecycle,
    compile_explicit_pcf,
    transition_commitment,
)

from .conftest import selection_for


def _hash_with_commitment(history, **changes):
    commitment = replace(history.proof_commitments[0], **changes)
    changed = replace(history, proof_commitments=(commitment,))
    return compile_explicit_pcf(changed, selection_for(changed)).canonical_hash


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("supporter_id", "SUPPORTER_B"),
        ("source_id", "EVIDENCE_SOURCE_B"),
        ("authority_id", "AUTHORITY_B"),
        ("human_approval_id", "APPROVAL_B"),
    ],
)
def test_semantic_identity_changes_change_hash(frontier, history, field, value):
    assert _hash_with_commitment(history, **{field: value}) != frontier.canonical_hash


def test_lifecycle_dispatch_and_future_interface_change_hash(frontier, history):
    consumed = transition_commitment(
        history.proof_commitments[0], CommitmentLifecycle.CONSUMED,
        consumed_fields=("dispatch_permission",),
    )
    consumed_history = replace(history, proof_commitments=(consumed,))
    assert compile_explicit_pcf(consumed_history, selection_for(consumed_history)).canonical_hash != frontier.canonical_hash

    release = replace(history.release_contract, dispatch_token_version="DISPATCH_V2")
    release_history = replace(history, release_contract=release)
    assert compile_explicit_pcf(release_history, selection_for(release_history)).canonical_hash != frontier.canonical_hash

    readable = replace(history.environment_interface, future_readable_fields=("temperature",))
    readable_history = replace(history, environment_interface=readable)
    assert compile_explicit_pcf(readable_history, selection_for(readable_history)).canonical_hash != frontier.canonical_hash

    mutable = replace(history.environment_interface, future_mutable_fields=("dispatch_state",))
    mutable_history = replace(history, environment_interface=mutable)
    assert compile_explicit_pcf(mutable_history, selection_for(mutable_history)).canonical_hash != frontier.canonical_hash


def test_consistent_release_episode_identity_change_changes_hash(frontier, history):
    commitment = replace(history.proof_commitments[0], release_episode_id="EPISODE_B")
    nodes = tuple(
        replace(item, release_episode_id="EPISODE_B")
        for item in history.proof_derivation_graph.nodes
    )
    graph = replace(history.proof_derivation_graph, nodes=nodes)
    residual = replace(history.residual_plan, release_episode_id="EPISODE_B")
    contract = replace(history.release_contract, release_episode_id="EPISODE_B")
    episode = replace(history.current_release_episode, release_episode_id="EPISODE_B")
    changed = replace(
        history,
        residual_plan=residual,
        proof_derivation_graph=graph,
        proof_commitments=(commitment,),
        release_contract=contract,
        current_release_episode=episode,
    )
    assert compile_explicit_pcf(changed, selection_for(changed)).canonical_hash != frontier.canonical_hash
