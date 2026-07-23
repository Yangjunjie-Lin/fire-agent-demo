"""Explicit database lifecycle for offline assurance persistence."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from fire_agent_demo.runtime.stages.context.state.runtime_state.schema import (
    SCHEMA_STATEMENTS,
)

from .migrations import apply_migrations


def _json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _load(value: str | None, default: Any) -> Any:
    if value is None:
        return default
    return json.loads(value)


def connect_assurance_database(
    path: str | Path, *, initialize: bool = True, read_only: bool = False
) -> sqlite3.Connection:
    """Open an explicit local research DB; no normal runtime path calls this."""
    db_path = Path(path)
    if read_only:
        connection = sqlite3.connect(
            f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True
        )
    else:
        if initialize:
            db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    if initialize and not read_only:
        for statement in SCHEMA_STATEMENTS:
            connection.execute(statement)
        apply_migrations(connection)
        connection.commit()
    return connection


@contextmanager
def assurance_transaction(
    connection: sqlite3.Connection,
) -> Iterator[sqlite3.Connection]:
    """Commit the caller's unit of work or rollback every statement in it."""
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise


__all__ = ["_json", "_load", "assurance_transaction", "connect_assurance_database"]
