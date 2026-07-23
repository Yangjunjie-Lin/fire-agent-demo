from __future__ import annotations

from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.contracts.common import ContractValidationError
from fire_agent_demo.runtime.assurance.invalidation import InvalidationPropagationResult
from fire_agent_demo.runtime.assurance.mode_selection import (
    AssuranceModeAnalysisPipeline,
    AssuranceResponseMode,
)
from fire_agent_demo.runtime.assurance.mode_selection.contracts import (
    AlternativeSupport,
    AssuranceModeDecision,
)
from fire_agent_demo.runtime.assurance.mode_selection.enums import DecisionStatus
from tests.assurance.mode_selection_fixtures import compile_prompt7_bundle


def test_mode_vocabulary_has_exactly_four_modes_and_no_fifth_mode():
    assert {item.value for item in AssuranceResponseMode} == {
        "NO_OP",
        "LOCAL_REPAIR",
        "GLOBAL_REPLAN",
        "IMMEDIATE_SAFE_BLOCK",
    }
    with pytest.raises(ValueError):
        AssuranceResponseMode("REVIEW")


def test_decision_status_vocabulary_is_frozen():
    assert {item.value for item in DecisionStatus} == {
        "DECIDED",
        "FAIL_CLOSED",
        "INVALID_INPUT",
        "INCOMPLETE_ANALYSIS",
    }


def test_real_prompt6_result_runs_full_pipeline_deterministically(assurance_db):
    bundle, propagation, first = compile_prompt7_bundle(assurance_db)
    second = AssuranceModeAnalysisPipeline().analyze(
        propagation_result=propagation,
        graph=propagation.graph_after,
        plan_version=bundle.initial_bundle.plan_version,
        at_time=propagation.event.effective_at,
    )
    assert first.decision.selected_mode == "IMMEDIATE_SAFE_BLOCK"
    assert first.decision.decision_status == "DECIDED"
    assert first.decision.decision_hash == second.decision.decision_hash
    assert first.decision.reason_codes == second.decision.reason_codes
    assert first.cut_analysis.analysis_hash == second.cut_analysis.analysis_hash
    assert (
        first.dominator_analysis.analysis_hash
        == second.dominator_analysis.analysis_hash
    )
    assert first.decision.decision_trace == second.decision.decision_trace
    assert first.decision.real_world_execution_allowed is False


def test_prompt6_propagation_result_round_trips_for_artifact_replay(assurance_db):
    _, propagation, _ = compile_prompt7_bundle(assurance_db)
    restored = InvalidationPropagationResult.from_dict(
        propagation.to_dict(), graph_after=propagation.graph_after
    )
    assert restored == propagation
    assert restored.propagation_hash == propagation.propagation_hash


def test_decision_stable_serialization_and_hash_round_trip(assurance_db):
    _, _, analysis = compile_prompt7_bundle(assurance_db)
    restored = AssuranceModeDecision.from_dict(analysis.decision.to_dict())
    assert restored == analysis.decision
    assert restored.decision_hash == analysis.decision.decision_hash
    assert restored.created_at.endswith("+00:00")
    assert all(len(item.input_values) > 1 for item in restored.decision_trace)


def test_decision_hash_corruption_is_rejected(assurance_db):
    _, _, analysis = compile_prompt7_bundle(assurance_db)
    with pytest.raises(ContractValidationError, match="decision_hash mismatch"):
        replace(analysis.decision, decision_hash="corrupted")


def test_model_generated_alternative_is_rejected():
    with pytest.raises(ContractValidationError, match="model-generated"):
        AlternativeSupport(
            alternative_id="ALT_LLM",
            kind="CATALOG_ACTION",
            target_id="ACT_TEST",
            source_object_ids=("SOURCE",),
            action_id="ACT_TEST",
            status="VALID",
            verified=True,
            catalog_member=True,
            plan_version_compatible=True,
            source="LLM_GENERATED",
        )


def test_graph_fingerprint_mismatch_fails_closed_to_global_replan(assurance_db):
    bundle, propagation, analysis = compile_prompt7_bundle(assurance_db)
    mismatched = replace(
        analysis.cut_analysis, graph_fingerprint="wrong", analysis_hash=""
    )
    from fire_agent_demo.runtime.assurance.contracts.common import stable_hash

    mismatched = replace(
        mismatched, analysis_hash=stable_hash(mismatched.semantic_dict())
    )
    from fire_agent_demo.runtime.assurance.mode_selection.selector import (
        AssuranceModeSelector,
    )

    decision = AssuranceModeSelector().select(
        propagation_result=propagation,
        graph=propagation.graph_after,
        plan_version=bundle.initial_bundle.plan_version,
        impact_features=replace(
            analysis.impact_features,
            currently_executing_action_affected=False,
            next_executable_action_affected=False,
            feature_hash="",
        ),
        segment_analysis=analysis.segment_analysis,
        cut_analysis=mismatched,
        dominator_analysis=analysis.dominator_analysis,
        local_feasibility=analysis.local_feasibility,
        global_assumptions=analysis.global_assumptions,
        alternative_analysis=analysis.alternative_analysis,
        hard_invariants=replace(
            analysis.hard_invariants,
            violated_invariants=(),
            at_risk_actions=(),
            next_step_violation=False,
            immediate_block_required=False,
            reason_codes=(),
            analysis_hash="",
        ),
        at_time=propagation.event.effective_at,
    )
    assert decision.selected_mode == "GLOBAL_REPLAN"
    assert decision.decision_status == "FAIL_CLOSED"
    assert "GRAPH_VERSION_MISMATCH" in decision.reason_codes
