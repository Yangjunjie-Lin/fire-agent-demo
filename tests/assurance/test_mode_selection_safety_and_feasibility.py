from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import jsonschema

from fire_agent_demo.runtime.assurance.contracts.common import (
    canonical_json,
    stable_hash,
)
from fire_agent_demo.runtime.assurance.mode_selection import (
    AlternativeSupportAnalyzer,
    HardInvariantAnalyzer,
    HardInvariantContext,
    LocalRepairFeasibilityAnalyzer,
)
from fire_agent_demo.runtime.assurance.mode_selection.contracts import (
    AlternativeSupport,
)
from tests.assurance.mode_selection_fixtures import (
    alternative_analysis,
    compile_prompt7_bundle,
    empty_cut,
    empty_dominator,
    hard_analysis,
    propagation_for_mode,
)


def test_mode_decision_json_schema_accepts_canonical_decision(assurance_db):
    _, _, analysis = compile_prompt7_bundle(assurance_db)
    schema = json.loads(
        Path("schemas/assurance_mode_v1/mode_decision.schema.json").read_text(
            encoding="utf-8"
        )
    )
    payload = json.loads(canonical_json(analysis.decision.to_dict()))
    jsonschema.Draft202012Validator(schema).validate(payload)


def test_hard_invariant_analyzer_covers_frontier_authority_and_release(assurance_db):
    bundle, propagation, _ = compile_prompt7_bundle(assurance_db)
    action_id = propagation.affected_action_ids[0]
    certificate_id = propagation.revoked_certificate_ids[0]
    result = HardInvariantAnalyzer().analyze(
        propagation_result=propagation,
        graph=propagation.graph_after,
        plan_version=bundle.initial_bundle.plan_version,
        context=HardInvariantContext(
            forbidden_action_ids=(action_id,),
            blocked_action_ids=(action_id,),
            safety_authority_denied_action_ids=(action_id,),
            active_certificate_ids=(certificate_id,),
            provably_safe_next_action_ids=(),
            frontier_requires_execution=True,
            release_execution_risk=True,
        ),
    )
    assert {
        "NEXT_ACTION_UNSAFE",
        "FORBIDDEN_ACTION_EXECUTABLE",
        "HARD_BLOCK_ACTIVE",
        "SAFETY_AUTHORITY_DENY",
        "REVOKED_CERTIFICATE_IN_USE",
        "STALE_RELEASE_STATE",
        "NO_PROVABLY_SAFE_NEXT_ACTION",
    } <= set(result.reason_codes)
    assert result.immediate_block_required


def test_hard_invariant_analyzer_fails_closed_on_critical_unknown_and_conflict(
    assurance_db,
):
    bundle, propagation, _ = compile_prompt7_bundle(assurance_db)
    uncertain = replace(
        propagation,
        unresolved_unknowns=("STATE_UNKNOWN",),
        unresolved_conflicts=("STATE_CONFLICT",),
        critical_assurance_lost=True,
        propagation_hash="PENDING",
    )
    uncertain = replace(
        uncertain, propagation_hash=stable_hash(uncertain.semantic_dict())
    )
    result = HardInvariantAnalyzer().analyze(
        propagation_result=uncertain,
        graph=uncertain.graph_after,
        plan_version=bundle.initial_bundle.plan_version,
    )
    assert "CRITICAL_STATE_UNKNOWN" in result.reason_codes
    assert "CRITICAL_STATE_CONFLICTED" in result.reason_codes
    assert result.immediate_block_required


def test_alternative_analyzer_counts_only_verified_valid_catalog_compatible_inputs(
    assurance_db,
):
    bundle, propagation, _ = compile_prompt7_bundle(assurance_db)
    candidates = (
        AlternativeSupport(
            alternative_id="ALT_VALID",
            kind="CATALOG_ACTION",
            target_id=propagation.affected_action_ids[0],
            source_object_ids=("SUPPORT_VALID",),
            action_id=propagation.affected_action_ids[0],
            status="VALID",
            verified=True,
            catalog_member=True,
            plan_version_compatible=True,
            source="ACTION_CATALOG",
        ),
        AlternativeSupport(
            alternative_id="ALT_UNKNOWN",
            kind="CATALOG_ACTION",
            target_id=propagation.affected_action_ids[0],
            source_object_ids=("SUPPORT_UNKNOWN",),
            action_id=propagation.affected_action_ids[0],
            status="UNKNOWN",
            verified=True,
            catalog_member=True,
            plan_version_compatible=True,
            source="ACTION_CATALOG",
        ),
        AlternativeSupport(
            alternative_id="ALT_UNVERIFIED",
            kind="CATALOG_ACTION",
            target_id=propagation.affected_action_ids[0],
            source_object_ids=("SUPPORT_UNVERIFIED",),
            action_id=propagation.affected_action_ids[0],
            status="VALID",
            verified=False,
            catalog_member=True,
            plan_version_compatible=True,
            source="ACTION_CATALOG",
        ),
        AlternativeSupport(
            alternative_id="ALT_FORGED_CATALOG_MEMBERSHIP",
            kind="CATALOG_ACTION",
            target_id=propagation.affected_action_ids[0],
            source_object_ids=("SUPPORT_FORGED",),
            action_id="ACT_NOT_IN_CATALOG",
            status="VALID",
            verified=True,
            catalog_member=True,
            plan_version_compatible=True,
            source="ACTION_CATALOG",
        ),
    )
    result = AlternativeSupportAnalyzer().analyze(
        graph=propagation.graph_after,
        plan_version=bundle.initial_bundle.plan_version,
        propagation_result=propagation,
        declared_alternatives=candidates,
    )
    assert result.valid_alternative_action_ids == (propagation.affected_action_ids[0],)
    forged = next(
        item
        for item in result.alternatives
        if item.alternative_id == "ALT_FORGED_CATALOG_MEMBERSHIP"
    )
    assert forged.catalog_member is False


def test_local_feasibility_requires_alternative_and_preserved_global_constraints(
    assurance_db,
):
    bundle, propagation, base = compile_prompt7_bundle(assurance_db)
    local_propagation = propagation_for_mode(propagation, mode="LOCAL_REPAIR")
    graph_fingerprint = local_propagation.graph_after.fingerprint()
    feasible = LocalRepairFeasibilityAnalyzer().analyze(
        propagation_result=local_propagation,
        plan_version=bundle.initial_bundle.plan_version,
        segment_analysis=base.segment_analysis,
        cut_analysis=empty_cut(graph_fingerprint),
        dominator_analysis=empty_dominator(graph_fingerprint),
        alternative_analysis=alternative_analysis(available=True),
        global_assumptions=base.global_assumptions,
        hard_invariants=hard_analysis(immediate=False),
    )
    assert feasible.feasibility_status == "FEASIBLE"
    no_alternative = LocalRepairFeasibilityAnalyzer().analyze(
        propagation_result=local_propagation,
        plan_version=bundle.initial_bundle.plan_version,
        segment_analysis=base.segment_analysis,
        cut_analysis=empty_cut(graph_fingerprint),
        dominator_analysis=empty_dominator(graph_fingerprint),
        alternative_analysis=alternative_analysis(available=False),
        global_assumptions=base.global_assumptions,
        hard_invariants=hard_analysis(immediate=False),
    )
    assert no_alternative.feasibility_status == "INFEASIBLE"
    assert "NO_VALID_ALTERNATIVE" in no_alternative.blocking_reasons


def test_local_feasibility_does_not_treat_unknown_analysis_as_feasible(assurance_db):
    bundle, propagation, base = compile_prompt7_bundle(assurance_db)
    local_propagation = propagation_for_mode(propagation, mode="LOCAL_REPAIR")
    incomplete_cut = empty_cut(
        local_propagation.graph_after.fingerprint(), complete=False
    )
    result = LocalRepairFeasibilityAnalyzer().analyze(
        propagation_result=local_propagation,
        plan_version=bundle.initial_bundle.plan_version,
        segment_analysis=base.segment_analysis,
        cut_analysis=incomplete_cut,
        dominator_analysis=empty_dominator(local_propagation.graph_after.fingerprint()),
        alternative_analysis=alternative_analysis(available=True),
        global_assumptions=base.global_assumptions,
        hard_invariants=hard_analysis(immediate=False),
    )
    assert result.feasibility_status == "UNKNOWN"
    assert not result.feasible
    assert "ANALYSIS_INCOMPLETE" in result.blocking_reasons
