from __future__ import annotations

import json
import sqlite3
from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.invalidation import (
    InvalidationPersistenceError,
    InvalidationService,
    compare_incremental_to_full,
    persist_counterexample,
    run_full_assurance_reverification,
)
from fire_agent_demo.runtime.assurance.storage import (
    AssuranceCertificateRepository,
    InvalidationRunRepository,
)

from tests.assurance.test_invalidation_engine import (
    T1,
    _bundle,
    _dependency,
    _event,
)


TABLES = (
    "actah_graph_snapshots",
    "invalidation_runs",
    "invalidation_object_changes",
    "certificate_revocations",
    "assurance_events",
)


def _counts(connection) -> dict[str, int]:
    return {
        table: int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        for table in TABLES
    }


def _invoke(connection, bundle, event, *, failure_hook=None, dry_run=False):
    return InvalidationService(
        connection, clock=lambda: T1, failure_hook=failure_hook
    ).propagate_and_persist(
        event=event,
        graph=bundle.actah_graph,
        plan_version=bundle.initial_bundle.plan_version,
        dependencies=bundle.compilation.compiled_dependencies,
        certificates=bundle.certificates,
        certificate_dependencies=bundle.certificate_dependencies,
        completeness_report=bundle.compilation.completeness_report,
        dependency_compilation_hash=bundle.compilation.compilation_hash,
        dry_run=dry_run,
    )


def test_invalidation_transaction_persists_and_retries_idempotently(assurance_db):
    bundle = _bundle(assurance_db, persist=True)
    event = _event(bundle, "RULE_SUPERSEDED", _dependency(bundle, "RULE"))
    before = _counts(assurance_db)

    first = _invoke(assurance_db, bundle, event)
    after_first = _counts(assurance_db)
    second = _invoke(assurance_db, bundle, event)

    assert first.already_exists is False
    assert second.already_exists is True
    assert second.run_record == first.run_record
    assert second.graph_after == first.graph_after
    assert {item.certificate_id for item in second.revoked_certificates} == {
        item.certificate_id for item in first.revoked_certificates
    }
    assert {item.assurance_event_id for item in second.assurance_events} == {
        item.assurance_event_id for item in first.assurance_events
    }
    assert _counts(assurance_db) == after_first
    assert after_first["invalidation_runs"] == before["invalidation_runs"] + 1
    assert (
        InvalidationService(assurance_db, clock=lambda: T1).current_release_eligibility(
            bundle.initial_bundle.plan_version.plan_version_id
        )
        is False
    )


def test_invalidation_dry_run_writes_nothing(assurance_db):
    bundle = _bundle(assurance_db, persist=True)
    event = _event(bundle, "RULE_SUPERSEDED", _dependency(bundle, "RULE"))
    before = _counts(assurance_db)
    result = _invoke(assurance_db, bundle, event, dry_run=True)
    assert result.dry_run is True
    assert result.propagation is not None
    assert _counts(assurance_db) == before


@pytest.mark.parametrize("checkpoint", ["graph", "changes", "revocations", "events"])
def test_invalidation_write_failure_rolls_back_without_orphans(
    assurance_db, checkpoint
):
    bundle = _bundle(assurance_db, persist=True)
    event = _event(bundle, "RULE_SUPERSEDED", _dependency(bundle, "RULE"))
    before = _counts(assurance_db)

    def fail(name: str) -> None:
        if name == checkpoint:
            raise RuntimeError(f"injected {checkpoint} failure")

    with pytest.raises(InvalidationPersistenceError, match="transaction failed"):
        _invoke(assurance_db, bundle, event, failure_hook=fail)

    assert _counts(assurance_db) == before
    stored = AssuranceCertificateRepository(assurance_db).list_by_plan_version(
        bundle.initial_bundle.plan_version.plan_version_id
    )
    assert all(item.revoked_at is None for item in stored)
    assert not InvalidationRunRepository(assurance_db).list_by_plan_version(
        bundle.initial_bundle.plan_version.plan_version_id
    )


def test_invalidation_history_and_revocation_are_immutable(assurance_db):
    bundle = _bundle(assurance_db, persist=True)
    event = _event(bundle, "RULE_SUPERSEDED", _dependency(bundle, "RULE"))
    persisted = _invoke(assurance_db, bundle, event)

    for table, field in (
        ("invalidation_runs", "created_at"),
        ("invalidation_object_changes", "created_at"),
        ("certificate_revocations", "revoked_at"),
    ):
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            assurance_db.execute(f"UPDATE {table} SET {field} = {field}")
        assurance_db.rollback()

    certificate_id = persisted.revoked_certificates[0].certificate_id
    with pytest.raises(sqlite3.IntegrityError, match="immutable except revocation"):
        assurance_db.execute(
            "UPDATE assurance_certificates SET revoked_at=NULL, "
            "verification_status='VERIFIED', release_eligibility='ELIGIBLE' "
            "WHERE certificate_id=?",
            (certificate_id,),
        )
    assurance_db.rollback()


def test_counterexample_fixture_contains_replay_inputs(assurance_db, tmp_path):
    bundle = _bundle(assurance_db)
    event = _event(bundle, "RULE_SUPERSEDED", _dependency(bundle, "RULE"))
    incremental = _invoke(assurance_db, bundle, event, dry_run=True).propagation
    assert incremental is not None
    full = run_full_assurance_reverification(
        event=event,
        graph=bundle.actah_graph,
        plan_version=bundle.initial_bundle.plan_version,
        dependencies=bundle.compilation.compiled_dependencies,
        certificates=bundle.certificates,
        certificate_dependencies=bundle.certificate_dependencies,
        completeness_report=bundle.compilation.completeness_report,
        at_time=T1,
    )
    mismatched_full = replace(
        full,
        release_eligibility=not full.release_eligibility,
        result_hash="forced-counterexample",
    )
    differential = compare_incremental_to_full(incremental, mismatched_full)
    target = persist_counterexample(
        tmp_path,
        incremental=incremental,
        full=mismatched_full,
        differential=differential,
        graph_before=bundle.actah_graph,
        plan_version=bundle.initial_bundle.plan_version,
        certificates=bundle.certificates,
        engine_version="test",
        config_hash="test-config",
    )
    assert target is not None
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert {
        "graph_before",
        "graph_after",
        "plan_version",
        "certificates",
        "event",
        "incremental_result",
        "full_result",
        "difference",
        "engine_version",
        "config_hash",
    } <= set(payload)
