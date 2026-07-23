from __future__ import annotations

import json
import sqlite3

import pytest

from fire_agent_demo.runtime.assurance.graph import ACTAHPersistenceError
from fire_agent_demo.runtime.assurance.storage import (
    ACTAHGraphSnapshotRepository,
    assurance_transaction,
)

from .actah_fixtures import build_prompt3_graph


def test_graph_snapshot_create_read_fingerprint_and_immutability(assurance_db):
    _, graph = build_prompt3_graph(assurance_db, persist_bundle=True)
    repository = ACTAHGraphSnapshotRepository(assurance_db)
    repository.create(graph)
    assurance_db.commit()
    restored = repository.get(graph.graph_id)
    assert restored == graph
    assert restored.fingerprint() == graph.fingerprint()
    assert repository.get_by_fingerprint(graph.fingerprint()) == graph
    assert repository.list_by_plan_version(graph.plan_version_id) == [graph]
    with pytest.raises(sqlite3.IntegrityError):
        repository.create(graph)
    row = assurance_db.execute(
        "SELECT * FROM actah_graph_snapshots WHERE graph_id=?", (graph.graph_id,)
    ).fetchone()
    with pytest.raises(sqlite3.IntegrityError):
        assurance_db.execute(
            "INSERT INTO actah_graph_snapshots (graph_id,scene_id,incident_id,plan_id,plan_version_id,snapshot_id,graph_version,schema_version,fingerprint,source_bundle_hash,completeness_status,payload_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "ACTAH_GRAPH_DUPLICATE_FINGERPRINT",
                row["scene_id"],
                row["incident_id"],
                row["plan_id"],
                row["plan_version_id"],
                row["snapshot_id"],
                row["graph_version"],
                row["schema_version"],
                row["fingerprint"],
                "different-source-bundle",
                row["completeness_status"],
                row["payload_json"],
                row["created_at"],
            ),
        )
    with pytest.raises(sqlite3.IntegrityError):
        assurance_db.execute(
            "UPDATE actah_graph_snapshots SET fingerprint='tampered' WHERE graph_id=?",
            (graph.graph_id,),
        )
    assurance_db.rollback()
    with pytest.raises(sqlite3.IntegrityError):
        assurance_db.execute(
            "DELETE FROM actah_graph_snapshots WHERE graph_id=?", (graph.graph_id,)
        )
    assurance_db.rollback()


def test_graph_snapshot_transaction_rolls_back_without_orphan_rows(assurance_db):
    _, graph = build_prompt3_graph(assurance_db, persist_bundle=True)
    repository = ACTAHGraphSnapshotRepository(assurance_db)
    with pytest.raises(RuntimeError, match="rollback"):
        with assurance_transaction(assurance_db):
            repository.create(graph)
            raise RuntimeError("rollback")
    assert repository.get(graph.graph_id) is None


def test_graph_payload_corruption_is_detected(assurance_db):
    _, graph = build_prompt3_graph(assurance_db, persist_bundle=True)
    repository = ACTAHGraphSnapshotRepository(assurance_db)
    repository.create(graph)
    assurance_db.commit()
    assurance_db.execute("DROP TRIGGER prevent_actah_graph_snapshots_update")
    payload = json.loads(graph.to_json())
    payload["source_bundle_hash"] = "tampered"
    assurance_db.execute(
        "UPDATE actah_graph_snapshots SET payload_json=? WHERE graph_id=?",
        (json.dumps(payload), graph.graph_id),
    )
    assurance_db.commit()
    with pytest.raises(ACTAHPersistenceError, match="fingerprint|column"):
        repository.get(graph.graph_id)


def test_graph_migration_is_repeated_idempotently_and_old_contract_rows_survive(
    assurance_db,
):
    _, graph = build_prompt3_graph(assurance_db, persist_bundle=True)
    repository = ACTAHGraphSnapshotRepository(assurance_db)
    repository.create(graph)
    assurance_db.commit()
    before = assurance_db.execute("SELECT COUNT(*) FROM plan_versions").fetchone()[0]
    from fire_agent_demo.runtime.assurance.storage.migrations import apply_migrations

    assert apply_migrations(assurance_db) == []
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM plan_versions").fetchone()[0]
        == before
    )
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM actah_graph_snapshots").fetchone()[0]
        == 1
    )


def test_graph_foreign_keys_prevent_missing_plan_version(assurance_db):
    with pytest.raises(sqlite3.IntegrityError):
        assurance_db.execute(
            "INSERT INTO actah_graph_snapshots (graph_id,scene_id,incident_id,plan_id,plan_version_id,snapshot_id,graph_version,schema_version,fingerprint,source_bundle_hash,completeness_status,payload_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "GRAPH_ORPHAN",
                "S",
                "I",
                "P",
                "MISSING",
                None,
                "ACTAH-v1",
                "a-cham-actah-graph-v1",
                "fp",
                "bundle",
                "INVALID",
                "{}",
                "2026-01-01T00:00:00+00:00",
            ),
        )
    assurance_db.rollback()


def test_offline_actah_cli_builds_all_artifacts_and_retries_idempotently(
    tmp_path, capsys
):
    from scripts.a_cham.build_actah_graph import main

    database = tmp_path / "offline.sqlite"
    output = tmp_path / "artifacts"
    arguments = ["--db", str(database), "--output-dir", str(output)]
    assert main(arguments) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["round_trip_equal"] is True
    assert first["validation_error_count"] == 0
    assert {"actah_graph.json", "actah_graph.mmd", "actah_graph.dot"} == {
        item.name for item in output.iterdir()
    }
    assert main(arguments) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["graph_id"] == first["graph_id"]
    assert second["fingerprint"] == first["fingerprint"]
    connection = sqlite3.connect(database)
    assert (
        connection.execute("SELECT COUNT(*) FROM actah_graph_snapshots").fetchone()[0]
        == 1
    )
    connection.close()
