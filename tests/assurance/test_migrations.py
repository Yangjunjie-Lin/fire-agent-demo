from __future__ import annotations

import sqlite3

import pytest

from fire_agent_demo.runtime.assurance.storage import connect_assurance_database
from fire_agent_demo.runtime.assurance.storage.migrations import (
    ACTAH_GRAPH_MIGRATION_ID,
    A_CHAM_MIGRATION_ID,
    DEPENDENCY_COMPILER_MIGRATION_ID,
    INVALIDATION_MIGRATION_ID,
    MODE_SELECTION_MIGRATION_ID,
    MARP_REPAIR_MIGRATION_ID,
    REVERIFICATION_MIGRATION_ID,
    apply_migrations,
)
import fire_agent_demo.runtime.assurance.storage.migrations as migration_module
from fire_agent_demo.runtime.stages.context.state.runtime_state.schema import (
    SCHEMA_STATEMENTS,
)


def test_empty_database_migrates_idempotently(assurance_db):
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM a_cham_schema_migrations"
        ).fetchone()[0]
        == 7
    )
    assert apply_migrations(assurance_db) == []
    tables = {
        row[0]
        for row in assurance_db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    assert {
        "state_snapshots",
        "state_deltas",
        "plan_versions",
        "plan_dependencies",
        "assurance_certificates",
        "certificate_dependencies",
        "verification_cache_entries",
        "assurance_events",
        "actah_graph_snapshots",
        "dependency_compilation_runs",
        "dependency_candidates",
        "invalidation_runs",
        "invalidation_object_changes",
        "certificate_revocations",
        "mode_selection_runs",
        "mode_decisions",
        "marp_problems",
        "repair_runs",
        "repair_candidates",
        "repair_solutions",
        "repair_verification_results",
    }.issubset(tables)
    assert {
        row[0]
        for row in assurance_db.execute(
            "SELECT migration_id FROM a_cham_schema_migrations"
        )
    } == {
        A_CHAM_MIGRATION_ID,
        ACTAH_GRAPH_MIGRATION_ID,
        DEPENDENCY_COMPILER_MIGRATION_ID,
        INVALIDATION_MIGRATION_ID,
        MODE_SELECTION_MIGRATION_ID,
        MARP_REPAIR_MIGRATION_ID,
        REVERIFICATION_MIGRATION_ID,
    }
    assert assurance_db.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_existing_state_events_are_preserved_and_extended(tmp_path):
    path = tmp_path / "legacy.sqlite"
    connection = sqlite3.connect(path)
    for statement in SCHEMA_STATEMENTS:
        connection.execute(statement)
    connection.execute(
        "INSERT INTO dynamic_entities(entity_id,entity_type,label,created_at) VALUES ('E1','sensor','Sensor 1','2026-01-01T00:00:00+00:00')"
    )
    connection.execute(
        "INSERT INTO state_events(entity_id,event_type,previous_status,new_status,payload_json,source,created_at) VALUES ('E1','state_update','ok','warn','{}','legacy','2026-01-01T00:00:00+00:00')"
    )
    connection.commit()
    connection.close()
    upgraded = connect_assurance_database(path)
    row = upgraded.execute(
        "SELECT event_key,scene_id,source_version,confidence FROM state_events"
    ).fetchone()
    assert tuple(row) == ("LEGACY_STATE_EVENT_1", "LEGACY", "legacy", 0.0)
    assert upgraded.execute("SELECT COUNT(*) FROM state_events").fetchone()[0] == 1
    upgraded.close()


def test_foreign_key_and_rollback(assurance_db):
    with pytest.raises(sqlite3.IntegrityError):
        assurance_db.execute(
            "INSERT INTO state_deltas(delta_id,scene_id,incident_id,from_snapshot_id,to_snapshot_id,changed_entities_json,added_entities_json,removed_entities_json,changed_fields_json,trigger_event_ids_json,detected_at,delta_hash,schema_version,created_at,updated_at,source,provenance_json,metadata_json) VALUES ('D','s','i','missing','missing','[]','[]','[]','{}','[]','2026-01-01T00:00:00+00:00','h','v','2026-01-01T00:00:00+00:00','2026-01-01T00:00:00+00:00','t','{}','{}')"
        )
    assurance_db.rollback()
    with pytest.raises(RuntimeError):
        with assurance_db:
            assurance_db.execute(
                "INSERT INTO a_cham_schema_migrations VALUES ('rollback_test','v','t','c')"
            )
            raise RuntimeError("rollback")
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM a_cham_schema_migrations WHERE migration_id='rollback_test'"
        ).fetchone()[0]
        == 0
    )


def test_migration_failure_does_not_record_version(tmp_path, monkeypatch):
    connection = sqlite3.connect(tmp_path / "failure.sqlite")
    for statement in SCHEMA_STATEMENTS:
        connection.execute(statement)
    connection.commit()

    def fail(_connection):
        raise RuntimeError("injected migration failure")

    monkeypatch.setattr(migration_module, "_create_tables", fail)
    with pytest.raises(RuntimeError, match="injected migration failure"):
        apply_migrations(connection)
    assert (
        connection.execute("SELECT COUNT(*) FROM a_cham_schema_migrations").fetchone()[
            0
        ]
        == 0
    )
    assert "event_key" not in {
        row[1] for row in connection.execute("PRAGMA table_info(state_events)")
    }
    connection.close()


def test_actah_migration_failure_rolls_back_and_existing_v1_store_upgrades(
    tmp_path, monkeypatch
):
    path = tmp_path / "v1_then_actah.sqlite"
    connection = sqlite3.connect(path)
    original = migration_module._create_actah_graph_snapshots

    def fail(_connection):
        raise RuntimeError("injected ACTAH migration failure")

    monkeypatch.setattr(migration_module, "_create_actah_graph_snapshots", fail)
    with pytest.raises(RuntimeError, match="ACTAH migration failure"):
        apply_migrations(connection)
    assert {
        row[0]
        for row in connection.execute(
            "SELECT migration_id FROM a_cham_schema_migrations"
        )
    } == {A_CHAM_MIGRATION_ID}
    assert (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='actah_graph_snapshots'"
        ).fetchone()
        is None
    )

    monkeypatch.setattr(migration_module, "_create_actah_graph_snapshots", original)
    assert apply_migrations(connection) == [
        ACTAH_GRAPH_MIGRATION_ID,
        DEPENDENCY_COMPILER_MIGRATION_ID,
        INVALIDATION_MIGRATION_ID,
        MODE_SELECTION_MIGRATION_ID,
        MARP_REPAIR_MIGRATION_ID,
        REVERIFICATION_MIGRATION_ID,
    ]
    assert (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='actah_graph_snapshots'"
        ).fetchone()
        is not None
    )
    assert apply_migrations(connection) == []
    connection.close()


def test_dependency_compiler_migration_failure_is_atomic(tmp_path, monkeypatch):
    connection = sqlite3.connect(tmp_path / "dependency_failure.sqlite")
    original = migration_module._create_dependency_compilation_tables

    def fail(conn):
        conn.execute("CREATE TABLE leaked_dependency_table(value TEXT)")
        raise RuntimeError("injected dependency compiler migration failure")

    monkeypatch.setattr(migration_module, "_create_dependency_compilation_tables", fail)
    with pytest.raises(RuntimeError, match="dependency compiler migration failure"):
        apply_migrations(connection)

    applied = {
        row[0]
        for row in connection.execute(
            "SELECT migration_id FROM a_cham_schema_migrations"
        )
    }
    assert applied == {A_CHAM_MIGRATION_ID, ACTAH_GRAPH_MIGRATION_ID}
    assert (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='leaked_dependency_table'"
        ).fetchone()
        is None
    )

    monkeypatch.setattr(
        migration_module, "_create_dependency_compilation_tables", original
    )
    assert apply_migrations(connection) == [
        DEPENDENCY_COMPILER_MIGRATION_ID,
        INVALIDATION_MIGRATION_ID,
        MODE_SELECTION_MIGRATION_ID,
        MARP_REPAIR_MIGRATION_ID,
        REVERIFICATION_MIGRATION_ID,
    ]
    assert apply_migrations(connection) == []
    connection.close()


def test_invalidation_migration_failure_is_atomic(tmp_path, monkeypatch):
    connection = sqlite3.connect(tmp_path / "invalidation_failure.sqlite")
    original = migration_module._create_invalidation_tables

    def fail(conn):
        conn.execute("CREATE TABLE leaked_invalidation_table(value TEXT)")
        raise RuntimeError("injected invalidation migration failure")

    monkeypatch.setattr(migration_module, "_create_invalidation_tables", fail)
    with pytest.raises(RuntimeError, match="invalidation migration failure"):
        apply_migrations(connection)
    applied = {
        row[0]
        for row in connection.execute(
            "SELECT migration_id FROM a_cham_schema_migrations"
        )
    }
    assert applied == {
        A_CHAM_MIGRATION_ID,
        ACTAH_GRAPH_MIGRATION_ID,
        DEPENDENCY_COMPILER_MIGRATION_ID,
    }
    assert (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='leaked_invalidation_table'"
        ).fetchone()
        is None
    )
    monkeypatch.setattr(migration_module, "_create_invalidation_tables", original)
    assert apply_migrations(connection) == [
        INVALIDATION_MIGRATION_ID,
        MODE_SELECTION_MIGRATION_ID,
        MARP_REPAIR_MIGRATION_ID,
        REVERIFICATION_MIGRATION_ID,
    ]
    assert apply_migrations(connection) == []
    connection.close()


def test_mode_selection_migration_failure_is_atomic(tmp_path, monkeypatch):
    connection = sqlite3.connect(tmp_path / "mode_selection_failure.sqlite")
    original = migration_module._create_mode_selection_tables

    def fail(conn):
        conn.execute("CREATE TABLE leaked_mode_selection_table(value TEXT)")
        raise RuntimeError("injected mode selection migration failure")

    monkeypatch.setattr(migration_module, "_create_mode_selection_tables", fail)
    with pytest.raises(RuntimeError, match="mode selection migration failure"):
        apply_migrations(connection)
    applied = {
        row[0]
        for row in connection.execute(
            "SELECT migration_id FROM a_cham_schema_migrations"
        )
    }
    assert applied == {
        A_CHAM_MIGRATION_ID,
        ACTAH_GRAPH_MIGRATION_ID,
        DEPENDENCY_COMPILER_MIGRATION_ID,
        INVALIDATION_MIGRATION_ID,
    }
    assert (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='leaked_mode_selection_table'"
        ).fetchone()
        is None
    )
    monkeypatch.setattr(migration_module, "_create_mode_selection_tables", original)
    assert apply_migrations(connection) == [
        MODE_SELECTION_MIGRATION_ID,
        MARP_REPAIR_MIGRATION_ID,
        REVERIFICATION_MIGRATION_ID,
    ]
    assert apply_migrations(connection) == []
    connection.close()


def test_marp_repair_migration_failure_is_atomic(tmp_path, monkeypatch):
    connection = sqlite3.connect(tmp_path / "repair_failure.sqlite")
    original = migration_module._create_marp_repair_tables

    def fail(conn):
        conn.execute("CREATE TABLE leaked_repair_table(value TEXT)")
        raise RuntimeError("injected repair migration failure")

    monkeypatch.setattr(migration_module, "_create_marp_repair_tables", fail)
    with pytest.raises(RuntimeError, match="repair migration failure"):
        apply_migrations(connection)
    applied = {
        row[0]
        for row in connection.execute(
            "SELECT migration_id FROM a_cham_schema_migrations"
        )
    }
    assert applied == {
        A_CHAM_MIGRATION_ID,
        ACTAH_GRAPH_MIGRATION_ID,
        DEPENDENCY_COMPILER_MIGRATION_ID,
        INVALIDATION_MIGRATION_ID,
        MODE_SELECTION_MIGRATION_ID,
    }
    assert (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='leaked_repair_table'"
        ).fetchone()
        is None
    )
    monkeypatch.setattr(migration_module, "_create_marp_repair_tables", original)
    assert apply_migrations(connection) == [
        MARP_REPAIR_MIGRATION_ID,
        REVERIFICATION_MIGRATION_ID,
    ]
    assert apply_migrations(connection) == []
    connection.close()


def test_reverification_migration_failure_is_atomic(tmp_path, monkeypatch):
    connection = sqlite3.connect(tmp_path / "reverification_failure.sqlite")
    original = migration_module._create_reverification_tables

    def fail(conn):
        conn.execute("CREATE TABLE leaked_reverification_table(value TEXT)")
        raise RuntimeError("injected reverification migration failure")

    monkeypatch.setattr(migration_module, "_create_reverification_tables", fail)
    with pytest.raises(RuntimeError, match="reverification migration failure"):
        apply_migrations(connection)
    applied = {
        row[0]
        for row in connection.execute(
            "SELECT migration_id FROM a_cham_schema_migrations"
        )
    }
    assert applied == {
        A_CHAM_MIGRATION_ID,
        ACTAH_GRAPH_MIGRATION_ID,
        DEPENDENCY_COMPILER_MIGRATION_ID,
        INVALIDATION_MIGRATION_ID,
        MODE_SELECTION_MIGRATION_ID,
        MARP_REPAIR_MIGRATION_ID,
    }
    assert (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='leaked_reverification_table'"
        ).fetchone()
        is None
    )
    monkeypatch.setattr(migration_module, "_create_reverification_tables", original)
    assert apply_migrations(connection) == [REVERIFICATION_MIGRATION_ID]
    assert apply_migrations(connection) == []
    connection.close()
