from __future__ import annotations

import sqlite3
from pathlib import Path

from fire_agent_demo.control_planes.resource_admin.storage.migrations import DROP_SQL, SCHEMA_SQL


def connect_database(path: Path | str, *, initialize: bool = True) -> sqlite3.Connection:
    value = str(path)
    if value != ":memory:":
        Path(value).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(value)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    if value != ":memory:":
        connection.execute("PRAGMA journal_mode = WAL")
    if initialize:
        connection.executescript(SCHEMA_SQL)
        _ensure_index_build_columns(connection)
        connection.commit()
    return connection


def rebuild_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(DROP_SQL)
    connection.executescript(SCHEMA_SQL)
    connection.commit()


def _ensure_index_build_columns(connection: sqlite3.Connection) -> None:
    existing = {
        str(row[1]) for row in connection.execute("PRAGMA table_info(index_builds)")
    }
    additions = {
        "resource_admin_index_sha256": "TEXT",
        "build_mode": "TEXT NOT NULL DEFAULT 'full_deterministic_rebuild'",
        "ephemeral_index": "INTEGER NOT NULL DEFAULT 0",
        "reusable_by_later_processes": "INTEGER NOT NULL DEFAULT 1",
    }
    for name, declaration in additions.items():
        if name not in existing:
            connection.execute(
                f"ALTER TABLE index_builds ADD COLUMN {name} {declaration}"
            )
