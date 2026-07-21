from __future__ import annotations

from dataclasses import replace
from typing import Any

from fire_agent_demo.runtime.assurance.contracts import PlanVersion
from fire_agent_demo.runtime.assurance.contracts.common import (
    stable_hash,
    stable_record_hash,
)
from fire_agent_demo.runtime.assurance.contracts.plan import (
    PLAN_VERSION_SCHEMA_VERSION_V2,
    plan_hash_projection,
)
from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.invalidation import InvalidationPropagationEngine
from fire_agent_demo.runtime.assurance.mode_selection.contracts import (
    AlternativeSupport,
    AlternativeSupportAnalysis,
    AssuranceCutAnalysis,
    AssuranceCutSet,
    AssuranceDominatorAnalysis,
    HardInvariantAnalysis,
    ImpactFeatures,
    LocalRepairFeasibility,
    TargetCutAnalysis,
    TargetDominatorResult,
)
from fire_agent_demo.runtime.assurance.mode_selection.enums import (
    FeasibilityStatus,
)
from fire_agent_demo.runtime.assurance.mode_selection.pipeline import (
    AssuranceModeAnalysisPipeline,
)
from scripts.a_cham.compile_initial_assurance import FIXED_TIME, _fixture
from scripts.a_cham.run_invalidation import EVENT_TIME, _default_event


def compile_prompt7_bundle(connection):
    runtime, state = _fixture()
    bundle = DependencyCompilationService(
        connection, clock=lambda: FIXED_TIME
    ).compile_and_persist(runtime, state_input=state)
    event = _default_event(bundle)
    propagation = InvalidationPropagationEngine().propagate(
        event=event,
        graph=bundle.actah_graph,
        plan_version=bundle.initial_bundle.plan_version,
        dependencies=bundle.compilation.compiled_dependencies,
        certificates=bundle.certificates,
        certificate_dependencies=bundle.certificate_dependencies,
        completeness_report=bundle.compilation.completeness_report,
        at_time=EVENT_TIME,
    )
    analysis = AssuranceModeAnalysisPipeline().analyze(
        propagation_result=propagation,
        graph=propagation.graph_after,
        plan_version=bundle.initial_bundle.plan_version,
        at_time=EVENT_TIME,
    )
    return bundle, propagation, analysis


def make_plan(steps: list[dict[str, Any]]) -> PlanVersion:
    payload: dict[str, Any] = {
        "plan_id": "PLAN_SEGMENTS",
        "plan_version_id": "PLANV_SEGMENTS",
        "version_number": 1,
        "parent_plan_version_id": None,
        "scene_id": "SCENE_TEST",
        "incident_id": "INCIDENT_TEST",
        "based_on_snapshot_id": None,
        "trigger_event_ids": [],
        "planning_mode": "INITIAL",
        "plan_steps": steps,
        "completed_step_ids": [],
        "candidate_source": "deterministic_test_fixture",
        "agent_brain_trace_id": None,
        "escp_result_id": "ESCP_SEGMENTS",
        "verification_status": "VERIFIED",
        "release_status": "ELIGIBLE",
        "plan_hash": "PENDING",
        "real_world_execution_allowed": False,
        "schema_version": PLAN_VERSION_SCHEMA_VERSION_V2,
        "created_at": FIXED_TIME,
        "updated_at": FIXED_TIME,
        "source": "deterministic_test_fixture",
        "provenance": {
            "resource_bundle_version": "resource-v1",
            "policy_bundle_version": "policy-v1",
            "verifier_versions": {"escp": "v1"},
        },
        "metadata": {},
    }
    payload["plan_hash"] = stable_record_hash(plan_hash_projection(payload))
    return PlanVersion(**payload)


def rehash(value, field: str):
    draft = replace(value, **{field: ""})
    semantic = getattr(draft, "semantic_dict")()
    return replace(draft, **{field: stable_hash(semantic)})


def empty_cut(graph_fingerprint: str, *, complete: bool = True):
    draft = AssuranceCutAnalysis(
        targets=(),
        analysis_method="EXACT" if complete else "BOUNDED_CONSERVATIVE",
        analysis_complete=complete,
        graph_fingerprint=graph_fingerprint,
        target_subgraph_size=0,
        cut_enumeration_count=0,
        proof_path_count=0,
        latency_ms=0.0,
        reason_codes=() if complete else ("ANALYSIS_INCOMPLETE",),
        analysis_hash="",
    )
    return rehash(draft, "analysis_hash")


def cut_hit(graph_fingerprint: str):
    members = ("INVALIDATED_SUPPORT",)
    cut = AssuranceCutSet(
        cut_id=f"ACUT_{stable_hash({'target_id': 'TARGET', 'members': list(members)})[:24].upper()}",
        target_id="TARGET",
        member_ids=members,
        is_critical=True,
        is_invalidated=True,
        is_partially_hit=False,
    )
    target = TargetCutAnalysis(
        target_id="TARGET",
        target_node_id="TARGET_NODE",
        minimal_cut_sets=(cut,),
        alternative_paths_remaining=0,
        analysis_complete=True,
        reason_codes=(),
    )
    draft = replace(
        empty_cut(graph_fingerprint),
        targets=(target,),
        cut_enumeration_count=1,
        proof_path_count=1,
        analysis_hash="",
    )
    return rehash(draft, "analysis_hash")


def empty_dominator(graph_fingerprint: str, *, hit: bool = False):
    targets = ()
    if hit:
        targets = (
            TargetDominatorResult(
                target_id="TARGET",
                target_node_id="TARGET_NODE",
                dominator_ids=("INVALIDATED_DOMINATOR",),
                critical_dominator_ids=("INVALIDATED_DOMINATOR",),
                invalidated_dominator_ids=("INVALIDATED_DOMINATOR",),
                dominator_scope=("INVALIDATED_DOMINATOR",),
                analysis_complete=True,
                reason_codes=(),
            ),
        )
    draft = AssuranceDominatorAnalysis(
        targets=targets,
        analysis_method="EXACT",
        analysis_complete=True,
        graph_fingerprint=graph_fingerprint,
        traversal_count=len(targets),
        target_subgraph_size=len(targets),
        latency_ms=0.0,
        reason_codes=(),
        analysis_hash="",
    )
    return rehash(draft, "analysis_hash")


def hard_analysis(*, immediate: bool):
    draft = HardInvariantAnalysis(
        violated_invariants=("HARD_BLOCK_ACTIVE",) if immediate else (),
        at_risk_actions=("ACT_OFFLINE_INSPECT",) if immediate else (),
        currently_executing_violation=immediate,
        next_step_violation=False,
        immediate_block_required=immediate,
        reason_codes=("HARD_BLOCK_ACTIVE",) if immediate else (),
        analysis_hash="",
    )
    return rehash(draft, "analysis_hash")


def alternative_analysis(*, available: bool):
    alternatives = ()
    support_ids = ()
    action_ids = ()
    reasons = ()
    if available:
        alternative = AlternativeSupport(
            alternative_id="ALT_VERIFIED",
            kind="CATALOG_ACTION",
            target_id="ACT_OFFLINE_INSPECT",
            source_object_ids=("ALT_SUPPORT",),
            action_id="ACT_OFFLINE_INSPECT",
            status="VALID",
            verified=True,
            catalog_member=True,
            plan_version_compatible=True,
            source="ACTION_CATALOG",
        )
        alternatives = (alternative,)
        action_ids = (alternative.action_id,)
        reasons = ("ALTERNATIVE_ACTION_AVAILABLE",)
    draft = AlternativeSupportAnalysis(
        alternatives=alternatives,
        valid_alternative_support_ids=support_ids,
        valid_alternative_action_ids=action_ids,
        targets_without_valid_alternatives=()
        if available
        else ("ACT_OFFLINE_INSPECT",),
        analysis_complete=True,
        reason_codes=reasons,
        analysis_hash="",
    )
    return rehash(draft, "analysis_hash")


def feasibility(status: str, segment_ids: tuple[str, ...]):
    enum_status = FeasibilityStatus(status)
    blockers = (
        ()
        if enum_status is FeasibilityStatus.FEASIBLE
        else ("LOCAL_REPAIR_INFEASIBLE",)
    )
    if enum_status in {FeasibilityStatus.UNKNOWN, FeasibilityStatus.CONFLICTED}:
        blockers = ("LOCAL_REPAIR_UNCERTAIN",)
    draft = LocalRepairFeasibility(
        feasible=enum_status is FeasibilityStatus.FEASIBLE,
        feasibility_status=enum_status.value,
        affected_segments=segment_ids,
        candidate_replacement_actions=("ACT_OFFLINE_INSPECT",)
        if enum_status is FeasibilityStatus.FEASIBLE
        else (),
        candidate_alternative_supports=(),
        preservable_prefix=(),
        preservable_suffix=(),
        hard_obligations_to_restore=(),
        required_state_refreshes=(),
        required_evidence_refreshes=(),
        required_hitl=(),
        global_constraints_preserved=True,
        blocking_reasons=blockers,
        analysis_hash="",
    )
    return rehash(draft, "analysis_hash")


def impact_from(base: ImpactFeatures, *, mode: str):
    fields: dict[str, Any] = {
        "hard_block_detected": False,
        "critical_assurance_lost": mode in {"GLOBAL_REPLAN", "IMMEDIATE_SAFE_BLOCK"},
        "affected_action_count": 0 if mode == "NO_OP" else 1,
        "critical_affected_action_count": 0 if mode == "NO_OP" else 1,
        "affected_step_count": 0 if mode == "NO_OP" else 1,
        "affected_downstream_count": 0,
        "affected_step_ratio": 0.0 if mode == "NO_OP" else 0.25,
        "affected_action_ratio": 0.0 if mode == "NO_OP" else 0.5,
        "affected_components_count": 0 if mode == "NO_OP" else 2,
        "independent_affected_regions": 0 if mode == "NO_OP" else 1,
        "contiguous_affected_segments": 0 if mode == "NO_OP" else 1,
        "invalidated_obligation_count": 0,
        "critical_obligation_loss_count": 0,
        "release_obligation_loss": False,
        "revoked_certificate_count": 0,
        "critical_certificate_revoked": False,
        "recheck_required_certificate_count": 0,
        "valid_alternative_support_count": 0 if mode != "LOCAL_REPAIR" else 1,
        "valid_alternative_action_count": 0 if mode != "LOCAL_REPAIR" else 1,
        "unknown_critical_count": 0,
        "conflicted_critical_count": 0,
        "resource_bundle_changed": False,
        "policy_bundle_changed": False,
        "rule_bundle_changed": False,
        "action_catalog_changed": False,
        "currently_executing_action_affected": mode == "IMMEDIATE_SAFE_BLOCK",
        "next_executable_action_affected": False,
        "feature_hash": "",
    }
    draft = replace(base, **fields)
    return rehash(draft, "feature_hash")


def propagation_for_mode(propagation, *, mode: str):
    affected = () if mode == "NO_OP" else propagation.affected_action_ids
    steps = () if mode == "NO_OP" else propagation.affected_plan_step_ids
    draft = replace(
        propagation,
        affected_action_ids=affected,
        invalidated_action_ids=affected,
        unknown_action_ids=(),
        conflicted_action_ids=(),
        affected_plan_step_ids=steps,
        affected_downstream_step_ids=(),
        invalidated_obligation_ids=(),
        unknown_obligation_ids=(),
        conflicted_obligation_ids=(),
        revoked_certificate_ids=(),
        recheck_required_certificate_ids=(),
        preservable_certificate_ids=tuple(propagation.certificate_dispositions),
        certificate_dispositions={
            key: "PRESERVE" for key in propagation.certificate_dispositions
        },
        plan_release_eligibility_after=propagation.plan_release_eligibility_before,
        release_eligibility_changed=False,
        hard_block_detected=mode == "IMMEDIATE_SAFE_BLOCK",
        critical_assurance_lost=mode in {"GLOBAL_REPLAN", "IMMEDIATE_SAFE_BLOCK"},
        unresolved_unknowns=(),
        unresolved_conflicts=(),
        reason_codes=(),
        errors=(),
        status="COMPLETED",
        propagation_hash="PENDING",
    )
    return replace(draft, propagation_hash=stable_hash(draft.semantic_dict()))


__all__ = [
    "alternative_analysis",
    "compile_prompt7_bundle",
    "cut_hit",
    "empty_cut",
    "empty_dominator",
    "feasibility",
    "hard_analysis",
    "impact_from",
    "make_plan",
    "propagation_for_mode",
    "rehash",
]
