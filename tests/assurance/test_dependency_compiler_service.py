from __future__ import annotations

import sqlite3
from copy import deepcopy

import pytest

from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.dependency.errors import (
    DependencyPersistenceError,
)
from fire_agent_demo.runtime.assurance.storage import (
    ACTAHGraphSnapshotRepository,
    AssuranceCertificateRepository,
    CertificateDependencyRepository,
    DependencyCandidateRepository,
    DependencyCompilationRepository,
    PlanDependencyRepository,
    PlanVersionRepository,
)

from scripts.a_cham.compile_initial_assurance import _fixture
from tests.assurance.prompt3_fixtures import make_runtime_result, make_state_input


FIXED_TIME = "2026-01-02T03:04:05+00:00"


def _compile(connection, *, failure_hook=None):
    runtime_result, state_input = _fixture()
    return DependencyCompilationService(
        connection, clock=lambda: FIXED_TIME, failure_hook=failure_hook
    ).compile_and_persist(runtime_result, state_input=state_input)


def test_full_closure_round_trip_authority_and_idempotency(assurance_db):
    first = _compile(assurance_db)
    second = _compile(assurance_db)

    assert first.already_exists is False
    assert second.already_exists is True
    assert first.compilation.compilation_hash == second.compilation.compilation_hash
    assert first.actah_graph.fingerprint() == second.actah_graph.fingerprint()
    assert first.compilation.status == "COMPLETE"
    assert not first.compilation.completeness_report.missing_critical_dependencies
    assert first.actah_graph.validate(at_time=FIXED_TIME).is_valid
    assert (
        DependencyCompilationRepository(assurance_db).get(
            first.compilation_record.compilation_id
        )
        == first.compilation_record
    )
    assert DependencyCandidateRepository(assurance_db).list_by_compilation(
        first.compilation_record.compilation_id
    ) == list(first.compilation.candidates)
    assert (
        PlanVersionRepository(assurance_db).get(
            first.initial_bundle.plan_version.plan_version_id
        )
        == first.initial_bundle.plan_version
    )
    assert len(
        PlanDependencyRepository(assurance_db).list_by_plan_version(
            first.initial_bundle.plan_version.plan_version_id
        )
    ) == len(first.compilation.compiled_dependencies)
    assert len(
        AssuranceCertificateRepository(assurance_db).list_by_plan_version(
            first.initial_bundle.plan_version.plan_version_id
        )
    ) == len(first.certificates)
    assert (
        ACTAHGraphSnapshotRepository(assurance_db).get_by_fingerprint(
            first.actah_graph.fingerprint()
        )
        == first.actah_graph
    )
    assert all(item.issued_by != "agent_brain" for item in first.certificates)
    assert all(not item.real_world_execution_allowed for item in first.certificates)
    assert all(
        CertificateDependencyRepository(assurance_db).get(
            item.certificate_dependency_id
        )
        == item
        for item in first.certificate_dependencies
    )


@pytest.mark.parametrize(
    "checkpoint", ["plan", "dependencies", "certificates", "graph", "audit"]
)
def test_transaction_failure_rolls_back_without_orphans(assurance_db, checkpoint):
    def fail(name: str) -> None:
        if name == checkpoint:
            raise RuntimeError(f"injected {checkpoint} failure")

    with pytest.raises(DependencyPersistenceError, match="transaction failed"):
        _compile(assurance_db, failure_hook=fail)

    for table in (
        "state_snapshots",
        "plan_versions",
        "plan_dependencies",
        "assurance_certificates",
        "certificate_dependencies",
        "assurance_events",
        "actah_graph_snapshots",
        "dependency_compilation_runs",
        "dependency_candidates",
    ):
        assert assurance_db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_compilation_and_candidate_rows_are_immutable(assurance_db):
    result = _compile(assurance_db)
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        assurance_db.execute(
            "UPDATE dependency_compilation_runs SET completeness_status='INVALID' WHERE compilation_id=?",
            (result.compilation_record.compilation_id,),
        )
    assurance_db.rollback()
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        assurance_db.execute(
            "DELETE FROM dependency_candidates WHERE compilation_id=?",
            (result.compilation_record.compilation_id,),
        )
    assurance_db.rollback()


def test_repository_detects_scalar_payload_corruption(assurance_db):
    result = _compile(assurance_db)
    candidate = result.compilation.candidates[0]
    assurance_db.execute("DROP TRIGGER prevent_dependency_candidates_update")
    assurance_db.execute(
        "UPDATE dependency_candidates SET relation_type='BLOCKS' WHERE compilation_id=? AND candidate_id=?",
        (result.compilation_record.compilation_id, candidate.candidate_id),
    )
    assurance_db.commit()
    with pytest.raises(DependencyPersistenceError, match="column/payload mismatch"):
        DependencyCandidateRepository(assurance_db).get(
            result.compilation_record.compilation_id, candidate.candidate_id
        )


def test_candidate_foreign_key_is_enforced(assurance_db):
    with pytest.raises(sqlite3.IntegrityError):
        assurance_db.execute(
            "INSERT INTO dependency_candidates(compilation_id,candidate_id,plan_version_id,candidate_status,dependency_type,relation_type,is_critical,payload_json) VALUES ('missing','candidate','missing','VALIDATED','RULE','SUPPORTS',1,'{}')"
        )
    assurance_db.rollback()


@pytest.mark.parametrize("mutation", ["missing_hitl", "final_gate_deny"])
def test_prompt5_certificate_integration_preserves_fail_closed_denies(
    assurance_db, mutation
):
    runtime_result = deepcopy(make_runtime_result())
    state_input = make_state_input()
    if mutation == "missing_hitl":
        runtime_result["hitl_result"] = {}
    else:
        runtime_result["final_gate_result"] = {
            "schema_version": "final-gate-decision-v3",
            "release_status": "denied",
            "final_status": "denied",
            "action_briefing_released": False,
            "visible_actions": [],
            "real_world_execution_allowed": False,
        }

    result = DependencyCompilationService(
        assurance_db, clock=lambda: FIXED_TIME
    ).compile_and_persist(runtime_result, state_input=state_input, dry_run=True)
    plan_certificate = next(
        item for item in result.certificates if item.certificate_type == "PLAN"
    )
    assert plan_certificate.verification_status in {"INCOMPLETE", "INVALID"}
    assert plan_certificate.release_eligibility == "NOT_ELIGIBLE"
    assert plan_certificate.issued_by == "deterministic_safety_assurance_engine"
