from __future__ import annotations

import sqlite3
from pathlib import Path

from fire_agent_demo.resource_admin.storage.migrations import DROP_SQL, SCHEMA_SQL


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
        connection.commit()
    return connection


def rebuild_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(DROP_SQL)
    connection.executescript(SCHEMA_SQL)
    connection.commit()
