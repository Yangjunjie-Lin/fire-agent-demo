from __future__ import annotations

import sqlite3

import pytest

from fire_agent_demo.runtime.assurance.adapters import (
    build_assurance_certificate_from_existing_verification,
    build_plan_version_from_existing_result,
    build_state_snapshot_from_current_state,
)
from fire_agent_demo.runtime.assurance.storage import (
    AssuranceCertificateRepository,
    PlanVersionRepository,
    StateSnapshotRepository,
    VerificationCacheRepository,
)
from fire_agent_demo.runtime.assurance.contracts import (
    VerificationCacheEntry,
    VERIFICATION_CACHE_SCHEMA_VERSION,
)


def _plan(snapshot_id: str):
    return build_plan_version_from_existing_result(
        {
            "selected_plan_id": "P1",
            "candidate_plans": [{"plan_id": "P1", "ordered_action_ids": ["A1"]}],
            "verification_result": {"plan_valid": True},
        },
        scene_id="s",
        incident_id="i",
        based_on_snapshot_id=snapshot_id,
        created_at="2026-01-01T00:00:00Z",
    )


def test_plan_version_is_immutable_and_unique(assurance_db):
    snapshot = build_state_snapshot_from_current_state(
        {},
        scene_id="s",
        incident_id="i",
        snapshot_version=1,
        captured_at="2026-01-01T00:00:00Z",
    )
    StateSnapshotRepository(assurance_db).create(snapshot)
    repository = PlanVersionRepository(assurance_db)
    plan = _plan(snapshot.snapshot_id)
    repository.create(plan)
    with pytest.raises(sqlite3.IntegrityError):
        repository.create(plan)
    with pytest.raises(sqlite3.DatabaseError):
        assurance_db.execute(
            "UPDATE plan_versions SET candidate_source='changed' WHERE plan_version_id=?",
            (plan.plan_version_id,),
        )
    assert repository.get(plan.plan_version_id) == plan
    with pytest.raises(sqlite3.DatabaseError):
        assurance_db.execute(
            "UPDATE state_snapshots SET completeness_status='PARTIAL' WHERE snapshot_id=?",
            (snapshot.snapshot_id,),
        )


def test_certificate_revocation_is_one_way(assurance_db):
    snapshot = build_state_snapshot_from_current_state(
        {},
        scene_id="s",
        incident_id="i",
        snapshot_version=1,
        captured_at="2026-01-01T00:00:00Z",
    )
    StateSnapshotRepository(assurance_db).create(snapshot)
    plan = _plan(snapshot.snapshot_id)
    PlanVersionRepository(assurance_db).create(plan)
    certificate = build_assurance_certificate_from_existing_verification(
        plan, {"plan_valid": True}, valid_from="2026-01-01T00:00:00Z"
    )
    repository = AssuranceCertificateRepository(assurance_db)
    repository.create(certificate)
    revoked = repository.revoke(
        certificate.certificate_id, revoked_at="2026-01-01T00:01:00Z", reason="test"
    )
    assert revoked.verification_status == "REVOKED"
    with pytest.raises((ValueError, sqlite3.DatabaseError)):
        repository.revoke(
            certificate.certificate_id,
            revoked_at="2026-01-01T00:02:00Z",
            reason="again",
        )


def test_cache_identity_includes_verifier_and_policy(assurance_db):
    snapshot = build_state_snapshot_from_current_state(
        {},
        scene_id="s",
        incident_id="i",
        snapshot_version=1,
        captured_at="2026-01-01T00:00:00Z",
    )
    StateSnapshotRepository(assurance_db).create(snapshot)
    plan = _plan(snapshot.snapshot_id)
    PlanVersionRepository(assurance_db).create(plan)
    certificate = build_assurance_certificate_from_existing_verification(
        plan, {"plan_valid": True}, valid_from="2026-01-01T00:00:00Z"
    )
    AssuranceCertificateRepository(assurance_db).create(certificate)
    base = dict(
        cache_entry_id="C1",
        certificate_id=certificate.certificate_id,
        plan_version_id=plan.plan_version_id,
        action_id="A1",
        dependency_hash="D",
        verifier_name="v",
        verifier_version="1",
        policy_bundle_version="p1",
        resource_bundle_hash="r",
        verification_result={"ok": True},
        valid_until=None,
        cache_status="VALID",
        schema_version=VERIFICATION_CACHE_SCHEMA_VERSION,
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
        source="test",
        provenance={},
        metadata={},
    )
    first = VerificationCacheEntry(**base)
    second = VerificationCacheEntry(
        **{**base, "cache_entry_id": "C2", "verifier_version": "2"}
    )
    repository = VerificationCacheRepository(assurance_db)
    repository.create(first)
    repository.create(second)
    assert repository.get_by_cache_key(first).cache_entry_id == "C1"
    assert first.cache_key() != second.cache_key()
