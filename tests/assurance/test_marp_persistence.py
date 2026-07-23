from __future__ import annotations

from dataclasses import replace
from copy import deepcopy

import pytest

from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.repair.persistence import (
    RepairPersistenceError,
    RepairPersistenceService,
)
from fire_agent_demo.runtime.assurance.repair.contracts import (
    MARPCandidateAction,
    MARPProblem,
    default_cost_config,
)
from fire_agent_demo.runtime.assurance.repair.service import MARPRepairService
from fire_agent_demo.runtime.assurance.repair.verification import (
    RepairVerificationContext,
)
from fire_agent_demo.runtime.assurance.storage import AssuranceCertificateRepository
from tests.assurance.prompt3_fixtures import (
    FIXED_TIME,
    make_runtime_result,
    make_state_input,
)
from tests.assurance.repair_fixtures import action_catalog, make_problem


def _base(connection):
    return DependencyCompilationService(
        connection, clock=lambda: FIXED_TIME
    ).compile_and_persist(make_runtime_result(), state_input=make_state_input())


def _problem(base):
    original = base.initial_bundle.plan_version
    return replace(
        make_problem(mode="IMMEDIATE_SAFE_BLOCK"),
        problem_id="MARP_PERSIST_BLOCK",
        original_plan_version_id=original.plan_version_id,
        scene_id=original.scene_id,
        incident_id=original.incident_id,
        current_snapshot_id=original.based_on_snapshot_id,
        problem_hash="",
    )


def _context(problem):
    return RepairVerificationContext(
        scene_id=problem.scene_id,
        incident_id=problem.incident_id,
        plan_id="PLAN_BLOCK",
        action_catalog=action_catalog(problem),
        evidence_registry={},
        incident={},
        risk_assessment={},
        decision_envelope={},
        canonical_input={},
        routing_plan={},
    )


def test_block_only_persists_audit_without_orphan_plan_or_certificate(assurance_db):
    base = _base(assurance_db)
    problem = _problem(base)
    initial_plan_count = assurance_db.execute(
        "SELECT COUNT(*) FROM plan_versions"
    ).fetchone()[0]
    initial_certificate_count = assurance_db.execute(
        "SELECT COUNT(*) FROM assurance_certificates"
    ).fetchone()[0]
    service = MARPRepairService(
        persistence_service=RepairPersistenceService(assurance_db)
    )
    execution = service.repair(
        problem=problem,
        original_plan=base.initial_bundle.plan_version,
        context=_context(problem),
        state_snapshot=base.initial_bundle.state_snapshot,
    )
    assert execution.result.status == "BLOCK_ONLY"
    assert assurance_db.execute("SELECT COUNT(*) FROM marp_problems").fetchone()[0] == 1
    assert assurance_db.execute("SELECT COUNT(*) FROM repair_runs").fetchone()[0] == 1
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM repair_solutions").fetchone()[0] == 2
    )
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM plan_versions").fetchone()[0]
        == initial_plan_count
    )
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM assurance_certificates").fetchone()[
            0
        ]
        == initial_certificate_count
    )
    event_types = {
        row[0]
        for row in assurance_db.execute(
            "SELECT event_type FROM assurance_events"
        ).fetchall()
    }
    assert {
        "MARP_COMPILATION_STARTED",
        "MARP_PROBLEM_COMPILED",
        "MARP_EXACT_SOLVER_COMPLETED",
        "MARP_SCALABLE_SOLVER_STARTED",
        "REPAIR_BLOCK_ONLY",
    } <= event_types


def test_duplicate_block_run_is_idempotent(assurance_db):
    base = _base(assurance_db)
    problem = _problem(base)
    service = MARPRepairService(
        persistence_service=RepairPersistenceService(assurance_db)
    )
    kwargs = {
        "problem": problem,
        "original_plan": base.initial_bundle.plan_version,
        "context": _context(problem),
        "state_snapshot": base.initial_bundle.state_snapshot,
    }
    first = service.repair(**kwargs)
    second = service.repair(**kwargs)
    assert first.result.repair_run_id == second.result.repair_run_id
    assert assurance_db.execute("SELECT COUNT(*) FROM repair_runs").fetchone()[0] == 1


def test_failure_transaction_rolls_back_problem_and_run(assurance_db):
    base = _base(assurance_db)
    problem = _problem(base)

    def fail(name):
        if name == "audit":
            raise RuntimeError("injected")

    service = MARPRepairService(
        persistence_service=RepairPersistenceService(assurance_db, failure_hook=fail)
    )
    with pytest.raises(RepairPersistenceError):
        service.repair(
            problem=problem,
            original_plan=base.initial_bundle.plan_version,
            context=_context(problem),
            state_snapshot=base.initial_bundle.state_snapshot,
        )
    assert assurance_db.execute("SELECT COUNT(*) FROM marp_problems").fetchone()[0] == 0
    assert assurance_db.execute("SELECT COUNT(*) FROM repair_runs").fetchone()[0] == 0


def test_repair_history_is_immutable(assurance_db):
    base = _base(assurance_db)
    problem = _problem(base)
    MARPRepairService(
        persistence_service=RepairPersistenceService(assurance_db)
    ).repair(
        problem=problem,
        original_plan=base.initial_bundle.plan_version,
        context=_context(problem),
        state_snapshot=base.initial_bundle.state_snapshot,
    )
    with pytest.raises(Exception):
        assurance_db.execute("UPDATE repair_runs SET status='REPAIR_ACCEPTED'")
    assurance_db.rollback()


def test_accepted_repair_persists_new_lineage_and_never_restores_old_certificate(
    assurance_db,
):
    base = _base(assurance_db)
    original = base.initial_bundle.plan_version
    config = default_cost_config()
    prepare, inspect = deepcopy(base.initial_bundle.normalized_result.action_catalog)
    safe = deepcopy(inspect)
    safe.update(
        {
            "action_id": "ACT_INSPECT_SAFE",
            "dependencies": ["ACT_PREPARE"],
            "requires_human_confirmation": False,
            "confirmation_ids": [],
        }
    )
    original_steps = tuple(deepcopy(original.plan_steps))

    def candidate(item, applicability="ALLOWED"):
        return MARPCandidateAction(
            action_id=item["action_id"],
            action_type=str(item.get("action_type") or "verification"),
            catalog_version="catalog-repair-v1",
            applicability=applicability,
            required_preconditions=tuple(item.get("preconditions") or ()),
            dependencies=tuple(item.get("dependencies") or ()),
            required_evidence=(),
            required_state=(),
            required_confirmations=(),
            resource_requirements=(),
            estimated_residual_risk=0.0,
            source="fixture_catalog",
            new_action_cost=4,
        )

    candidates = (candidate(prepare), candidate(inspect, "DISALLOWED"), candidate(safe))
    problem = MARPProblem(
        problem_id="MARP_ACCEPTED_FIXTURE",
        scene_id=original.scene_id,
        incident_id=original.incident_id,
        original_plan_version_id=original.plan_version_id,
        event_id="EVENT_REPAIR_FIXTURE",
        propagation_run_id="PROP_REPAIR_FIXTURE",
        mode_decision_id="MODE_REPAIR_FIXTURE",
        mode="LOCAL_REPAIR",
        repair_scope="LOCAL_REPAIR",
        original_steps=original_steps,
        preserved_step_ids=(original_steps[0]["step_id"],),
        mutable_step_ids=(original_steps[1]["step_id"],),
        removable_step_ids=(original_steps[1]["step_id"],),
        candidate_action_ids=tuple(sorted(item.action_id for item in candidates)),
        candidate_actions=candidates,
        hard_obligations=({"obligation_id": "OBL_INSPECT", "hard": True},),
        soft_objectives=({"type": "reverification_scope", "scope": "ENTIRE_PLAN"},),
        forbidden_action_ids=(),
        blocked_action_ids=(),
        mandatory_action_ids=("ACT_PREPARE", "ACT_INSPECT_SAFE"),
        ordering_constraints=(
            {"action_id": "ACT_INSPECT_SAFE", "depends_on": ["ACT_PREPARE"]},
        ),
        precondition_constraints=(),
        state_constraints=(),
        evidence_constraints=(),
        confirmation_constraints=(),
        resource_constraints=(),
        mode_scope_constraints=(),
        current_snapshot_id=original.based_on_snapshot_id,
        graph_fingerprint=base.actah_graph.fingerprint(),
        dependency_compilation_hash=base.compilation.compilation_hash,
        invalidation_hash="invalidation-repair-fixture",
        mode_decision_hash="mode-repair-fixture",
        cost_config_hash=config.config_hash,
        completeness_status="COMPLETE",
        cost_config=config,
        created_at=FIXED_TIME,
    )
    prepare_proof, inspect_proof = deepcopy(
        base.initial_bundle.normalized_result.action_supports
    )
    safe_proof = deepcopy(inspect_proof)
    safe_proof["action_id"] = "ACT_INSPECT_SAFE"
    for support in safe_proof.get("rule_supports", []):
        support["action_id"] = "ACT_INSPECT_SAFE"
    context = RepairVerificationContext(
        scene_id=original.scene_id,
        incident_id=original.incident_id,
        plan_id=original.plan_id,
        action_catalog=(prepare, inspect, safe),
        evidence_registry={"schema_version": "evidence-registry-v2"},
        incident={},
        risk_assessment={
            "risk_level": "medium",
            "risk_severity_score": 0.2,
            "confidence_score": 0.9,
        },
        decision_envelope={
            "mandatory_actions": ["ACT_PREPARE", "ACT_INSPECT_SAFE"],
            "forbidden_action_ids": [],
            "mandatory_blocked_actions": [],
            "mandatory_confirmation_ids": [],
        },
        canonical_input={"scenario": "repair fixture"},
        routing_plan={},
        proof_records=(prepare_proof, safe_proof),
        resource_bundle_version="RESOURCE_BUNDLE_V1",
        policy_bundle_version="POLICY_BUNDLE_V1",
        verifier_versions={
            "escp": "escp-verifier-v1",
            "safety": "safety-decision-v2",
            "hitl": "hitl-release-receipt-v1",
            "final_gate": "final-gate-decision-v3",
        },
        safety_adapter=lambda payload: {
            "schema_version": "safety-decision-v2",
            "decision_status": "approved",
            "status": "approved",
            "safety_approved_actions": payload["agent_brain"]["candidate_actions"],
            "conditionally_approved_actions": [],
            "blocked_actions": [],
            "blocked_actions_enforced": [],
            "required_confirmations": [],
            "requires_human_confirmation": False,
            "real_world_execution_allowed": False,
            "policy_trace": {
                "policy_bundle_id": "POLICY_BUNDLE_V1",
                "policy_bundle_sha256": "fixture",
            },
        },
        hitl_adapter=lambda _safety, _responses: {
            "status": "human_confirmation_not_required",
            "hitl_release_receipt": {
                "receipt_schema_version": "hitl-release-receipt-v1",
                "required_confirmation_ids": [],
                "approved_confirmation_ids": [],
                "rejected_confirmation_ids": [],
                "pending_confirmation_ids": [],
                "all_required_confirmations_resolved": True,
                "release_eligible": True,
                "receipt_sha256": "repair-receipt",
            },
            "real_world_execution_allowed": False,
        },
        final_gate_adapter=lambda **_kwargs: {
            "schema_version": "final-gate-decision-v3",
            "release_status": "released",
            "final_status": "released",
            "action_briefing_released": True,
            "visible_actions": [prepare, safe],
            "release_certificate": {"certificate_id": "RELEASE_REPAIR_FIXTURE"},
            "real_world_execution_allowed": False,
        },
        clock=lambda: FIXED_TIME,
    )
    old_repo = AssuranceCertificateRepository(assurance_db)
    old_certificate = base.certificates[0]
    revoked = old_repo.revoke(
        old_certificate.certificate_id, revoked_at=FIXED_TIME, reason="fixture_revoke"
    )
    assurance_db.commit()
    execution = MARPRepairService(
        persistence_service=RepairPersistenceService(assurance_db)
    ).repair(
        problem=problem,
        original_plan=original,
        context=context,
        state_snapshot=base.initial_bundle.state_snapshot,
        old_certificates=(revoked, *base.certificates[1:]),
        graph=base.actah_graph,
    )
    assert execution.result.status == "REPAIR_ACCEPTED", execution.fallback_audit
    assert execution.lifecycle is not None
    assert (
        execution.lifecycle.plan_version.parent_plan_version_id
        == original.plan_version_id
    )
    assert execution.lifecycle.plan_version.plan_version_id != original.plan_version_id
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM dependency_compilation_runs WHERE plan_version_id=?",
            (execution.lifecycle.plan_version.plan_version_id,),
        ).fetchone()[0]
        == 1
    )
    assert assurance_db.execute(
        "SELECT COUNT(*) FROM dependency_candidates WHERE plan_version_id=?",
        (execution.lifecycle.plan_version.plan_version_id,),
    ).fetchone()[0] == len(execution.lifecycle.dependency_compilation.candidates)
    assert old_repo.get(old_certificate.certificate_id).verification_status == "REVOKED"
    assert all(
        item.certificate_id != old_certificate.certificate_id
        for item in execution.lifecycle.certificates
    )
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM repair_runs WHERE status='REPAIR_ACCEPTED'"
        ).fetchone()[0]
        == 1
    )
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM assurance_events WHERE event_type='REPAIR_ACCEPTED'"
        ).fetchone()[0]
        == 1
    )
