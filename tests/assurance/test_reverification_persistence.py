from __future__ import annotations

from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.reverification import (
    AuthorityVerificationResult,
    ReverificationPersistenceError,
    SelectiveReverificationService,
)
from tests.assurance.reverification_fixtures import (
    REVERIFY_TIME,
    compile_base,
    make_bundle,
    recorded_authority,
)


def _inputs(connection):
    base = compile_base(connection)
    return (
        make_bundle(base),
        make_bundle(base, target=True, persist=True, connection=connection),
    )


def test_reverification_transaction_persists_complete_append_only_closure(
    assurance_db,
):
    old, new = _inputs(assurance_db)
    old_payloads = {item.certificate_id: item.to_dict() for item in old.certificates}
    outcome = SelectiveReverificationService(
        connection=assurance_db, clock=lambda: REVERIFY_TIME
    ).run(old_bundle=old, new_bundle=new, authority=recorded_authority())
    assert outcome.persisted
    assert outcome.equivalence.equivalent
    assert len(outcome.derived_certificates) == len(new.action_verdicts) + 1
    for table in (
        "semantic_diffs",
        "reverification_scopes",
        "reverification_runs",
        "certificate_reuse_decisions",
        "incremental_verification_results",
        "equivalence_results",
    ):
        assert assurance_db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM verification_cache_entries WHERE schema_version='a-cham-verification-cache-v2'"
        ).fetchone()[0]
        == 1
    )
    assert assurance_db.execute(
        "SELECT COUNT(*) FROM assurance_certificates WHERE source='selective_reverification_certificate_issuer'"
    ).fetchone()[0] == len(outcome.derived_certificates)
    from fire_agent_demo.runtime.assurance.storage import AssuranceCertificateRepository

    repository = AssuranceCertificateRepository(assurance_db)
    assert {
        item: repository.get(item).to_dict() for item in old_payloads
    } == old_payloads


def test_duplicate_run_is_idempotent_and_issues_no_duplicate_certificate(assurance_db):
    old, new = _inputs(assurance_db)
    service = SelectiveReverificationService(
        connection=assurance_db, clock=lambda: REVERIFY_TIME
    )
    first = service.run(old_bundle=old, new_bundle=new, authority=recorded_authority())
    second = service.run(old_bundle=old, new_bundle=new, authority=recorded_authority())
    assert first.run_id == second.run_id
    assert not second.persisted
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM reverification_runs").fetchone()[0]
        == 1
    )
    assert assurance_db.execute(
        "SELECT COUNT(*) FROM assurance_certificates WHERE source='selective_reverification_certificate_issuer'"
    ).fetchone()[0] == len(first.derived_certificates)


def test_failure_rolls_back_new_certificates_run_equivalence_and_events(assurance_db):
    old, new = _inputs(assurance_db)

    def fail(name):
        if name == "certificates":
            raise RuntimeError("injected")

    service = SelectiveReverificationService(
        connection=assurance_db,
        clock=lambda: REVERIFY_TIME,
        failure_hook=fail,
    )
    with pytest.raises(ReverificationPersistenceError):
        service.run(old_bundle=old, new_bundle=new, authority=recorded_authority())
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM reverification_runs").fetchone()[0]
        == 0
    )
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM equivalence_results").fetchone()[0]
        == 0
    )
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM assurance_certificates WHERE source='selective_reverification_certificate_issuer'"
        ).fetchone()[0]
        == 0
    )


def test_unsafe_mismatch_is_persisted_and_cannot_issue_certificate(assurance_db):
    old, new = _inputs(assurance_db)
    authority = recorded_authority()
    original_full = authority.full_verifier

    def unsafe_full(bundle):
        result = original_full(bundle)
        action_verdicts = dict(result.action_verdicts)
        action_verdicts["ACT_PREPARE"] = "INVALID"
        return AuthorityVerificationResult(
            action_verdicts=action_verdicts,
            obligation_verdicts=result.obligation_verdicts,
            dependency_verdicts=result.dependency_verdicts,
            escp_status="INVALID",
            safety_status="INVALID",
            hitl_status=result.hitl_status,
            final_gate_status="INVALID",
            release_eligibility=False,
            certificate_validity={},
            verifier_calls=result.verifier_calls,
            escp_calls=result.escp_calls,
            safety_calls=result.safety_calls,
            latency_ms=result.latency_ms,
        )

    authority = replace(authority, full_verifier=unsafe_full)
    outcome = SelectiveReverificationService(
        connection=assurance_db, clock=lambda: REVERIFY_TIME
    ).run(old_bundle=old, new_bundle=new, authority=authority)
    assert outcome.equivalence.unsafe_incremental_acceptance
    assert not outcome.derived_certificates
    row = assurance_db.execute(
        "SELECT unsafe_incremental_acceptance FROM equivalence_results"
    ).fetchone()
    assert row[0] == 1
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM assurance_events WHERE event_type='INCREMENTAL_FULL_MISMATCH_DETECTED'"
        ).fetchone()[0]
        == 1
    )


def test_reverification_history_is_immutable(assurance_db):
    old, new = _inputs(assurance_db)
    SelectiveReverificationService(
        connection=assurance_db, clock=lambda: REVERIFY_TIME
    ).run(old_bundle=old, new_bundle=new, authority=recorded_authority())
    with pytest.raises(Exception):
        assurance_db.execute("UPDATE reverification_runs SET equivalent=0")
    assurance_db.rollback()
