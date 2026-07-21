from __future__ import annotations

import sqlite3
from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.adapters import (
    CompilationPersistenceError,
    InitialAssuranceCompilationService,
)
from fire_agent_demo.runtime.assurance.contracts import ContractValidationError
from fire_agent_demo.runtime.assurance.storage import (
    AssuranceCertificateRepository,
    AssuranceEventRepository,
    CertificateDependencyRepository,
    PlanDependencyRepository,
)
from tests.assurance.prompt3_fixtures import (
    fixed_clock,
    make_runtime_result,
    make_state_input,
)


def compile_result(assurance_db, runtime=None, **kwargs):
    service = InitialAssuranceCompilationService(assurance_db, clock=fixed_clock)
    return service.compile_and_persist(
        runtime or make_runtime_result(), state_input=make_state_input(), **kwargs
    )


def test_action_and_plan_certificates_are_deterministic_and_release_bound(assurance_db):
    result = compile_result(assurance_db)
    assert [item.certificate_type for item in result.assurance_certificates] == [
        "ACTION",
        "ACTION",
        "PLAN",
    ]
    assert all(
        item.issued_by == "deterministic_safety_assurance_engine"
        for item in result.assurance_certificates
    )
    assert all(
        item.real_world_execution_allowed is False
        for item in result.assurance_certificates
    )
    assert all(
        item.verification_status == "VERIFIED" for item in result.assurance_certificates
    )
    plan_certificate = result.assurance_certificates[-1]
    assert plan_certificate.release_eligibility == "ELIGIBLE"
    assert len(result.certificate_dependencies) >= len(result.plan_dependencies)
    assert all(
        item.certificate_id
        in {cert.certificate_id for cert in result.assurance_certificates}
        for item in result.certificate_dependencies
    )
    assert all(
        item.dependency_id in {dep.dependency_id for dep in result.plan_dependencies}
        for item in result.certificate_dependencies
    )
    assert result.plan_version.provenance["authority"] == "escp"
    assert result.assurance_events[-1].event_type == "CERTIFICATE_DEPENDENCY_LINKED"


def test_agent_brain_cannot_be_certificate_issuer(assurance_db):
    result = compile_result(
        assurance_db,
    )
    certificate = result.assurance_certificates[-1]
    with pytest.raises(ContractValidationError, match="Agent Brain"):
        replace(certificate, issued_by="agent_brain")


@pytest.mark.parametrize(
    "mutation, expected_plan_status",
    [
        ("safety_deny", "INVALID"),
        ("final_deny", "INVALID"),
        ("missing_hitl", "INCOMPLETE"),
        ("rejected_hitl", "INVALID"),
        ("stale_state", "INVALID"),
        ("conflicted_state", "INVALID"),
        ("forbidden_action", "INVALID"),
        ("blocked_action", "INVALID"),
        ("mandatory_missing", "INVALID"),
        ("missing_dependency", "INCOMPLETE"),
    ],
)
def test_certificate_fail_closed_for_authority_and_dependency_failures(
    assurance_db, mutation, expected_plan_status
):
    runtime = make_runtime_result()
    if mutation == "safety_deny":
        runtime["safety_result"]["decision_status"] = "blocked"
        runtime["safety_result"]["safety_approved_actions"] = []
        runtime["safety_result"]["conditionally_approved_actions"] = []
    elif mutation == "final_deny":
        runtime["final_gate_result"]["release_status"] = "blocked_by_integrity"
        runtime["final_gate_result"]["action_briefing_released"] = False
    elif mutation == "missing_hitl":
        runtime["hitl_result"] = {}
    elif mutation == "rejected_hitl":
        receipt = runtime["hitl_result"]["hitl_release_receipt"]
        receipt["approved_confirmation_ids"] = []
        receipt["rejected_confirmation_ids"] = ["CONFIRM_INSPECT"]
    elif mutation == "stale_state":
        runtime["escp_result"]["proof_carrying_supports"][1]["state_supports"][0][
            "record"
        ]["is_stale"] = True
        runtime["escp_result"]["proof_carrying_supports"][1]["state_supports"][0][
            "valid"
        ] = False
    elif mutation == "conflicted_state":
        runtime["escp_result"]["proof_carrying_supports"][1]["state_supports"][0][
            "record"
        ]["unresolved_conflict"] = True
    elif mutation == "forbidden_action":
        runtime["agent_output"]["decision_envelope"]["forbidden_action_ids"] = [
            "ACT_INSPECT"
        ]
    elif mutation == "blocked_action":
        runtime["agent_output"]["decision_envelope"]["mandatory_blocked_actions"] = [
            {"blocked_action_id": "ACT_INSPECT"}
        ]
        runtime["safety_result"]["blocked_actions"] = [{"action_id": "ACT_INSPECT"}]
    elif mutation == "mandatory_missing":
        runtime["agent_output"]["decision_envelope"]["mandatory_actions"] = [
            "ACT_PREPARE",
            "ACT_NOT_SELECTED",
        ]
    elif mutation == "missing_dependency":
        runtime["escp_result"]["proof_carrying_supports"] = [
            runtime["escp_result"]["proof_carrying_supports"][0]
        ]
    result = compile_result(assurance_db, runtime)
    plan_certificate = next(
        item
        for item in result.assurance_certificates
        if item.certificate_type == "PLAN"
    )
    assert plan_certificate.verification_status == expected_plan_status
    assert plan_certificate.release_eligibility == "NOT_ELIGIBLE"
    assert plan_certificate.failure_reasons


def test_dry_run_has_no_rows_and_retry_is_idempotent(assurance_db):
    service = InitialAssuranceCompilationService(assurance_db, clock=fixed_clock)
    dry = service.compile_and_persist(
        make_runtime_result(), state_input=make_state_input(), dry_run=True
    )
    assert dry.dry_run is True
    assert assurance_db.execute("SELECT COUNT(*) FROM plan_versions").fetchone()[0] == 0
    first = service.compile_and_persist(
        make_runtime_result(), state_input=make_state_input()
    )
    second = service.compile_and_persist(
        make_runtime_result(), state_input=make_state_input()
    )
    assert first.already_exists is False
    assert second.already_exists is True
    assert second.plan_version.plan_hash == first.plan_version.plan_hash
    assert second.assurance_certificates == tuple(
        AssuranceCertificateRepository(assurance_db).list_by_plan_version(
            first.plan_version.plan_version_id
        )
    )


@pytest.mark.parametrize(
    "repository_class, table_name",
    [
        (PlanDependencyRepository, "plan_dependencies"),
        (AssuranceCertificateRepository, "assurance_certificates"),
        (CertificateDependencyRepository, "certificate_dependencies"),
        (AssuranceEventRepository, "assurance_events"),
    ],
)
def test_any_key_write_failure_rolls_back_entire_bundle(
    assurance_db, monkeypatch, repository_class, table_name
):
    def fail_create(self, record):
        raise sqlite3.IntegrityError(f"injected failure for {table_name}")

    monkeypatch.setattr(repository_class, "create", fail_create)
    service = InitialAssuranceCompilationService(assurance_db, clock=fixed_clock)
    with pytest.raises(CompilationPersistenceError):
        service.compile_and_persist(
            make_runtime_result(), state_input=make_state_input()
        )
    for table in (
        "state_snapshots",
        "plan_versions",
        "plan_dependencies",
        "assurance_certificates",
        "certificate_dependencies",
        "assurance_events",
    ):
        assert assurance_db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_no_orphan_rows_and_foreign_keys_after_success(assurance_db):
    result = compile_result(assurance_db)
    assert assurance_db.execute("PRAGMA foreign_key_check").fetchall() == []
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM assurance_certificates WHERE plan_version_id NOT IN (SELECT plan_version_id FROM plan_versions)"
        ).fetchone()[0]
        == 0
    )
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM certificate_dependencies WHERE certificate_id NOT IN (SELECT certificate_id FROM assurance_certificates)"
        ).fetchone()[0]
        == 0
    )
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM assurance_events WHERE plan_version_id NOT IN (SELECT plan_version_id FROM plan_versions)"
        ).fetchone()[0]
        == 0
    )
    assert result.compilation_status == "VERIFIED"
