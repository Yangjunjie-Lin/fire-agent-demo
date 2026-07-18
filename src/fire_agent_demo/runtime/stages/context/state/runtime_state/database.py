from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.runtime.stages.context.state.runtime_state.schema import (
    SCHEMA_STATEMENTS,
    resolve_dynamic_state_db_path,
)


DEFAULT_MAX_AGE_SECONDS = 300


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(value: datetime | None = None) -> str:
    value = value or utc_now()

    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc).isoformat()


def parse_iso(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed.astimezone(timezone.utc)


def json_dumps(value: dict[str, Any] | None) -> str | None:
    if value is None:
        return None

    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def json_loads(value: str | None) -> dict[str, Any]:
    if not value:
        return {}

    parsed = json.loads(value)
    return parsed if isinstance(parsed, dict) else {"value": parsed}


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = resolve_dynamic_state_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_dynamic_state_db(db_path: str | Path | None = None) -> None:
    with closing(connect(db_path)) as connection:
        for statement in SCHEMA_STATEMENTS:
            connection.execute(statement)
        connection.commit()


def upsert_entity(
    db_path: str | Path | None,
    entity_id: str,
    entity_type: str,
    label: str,
    location: str | None = None,
    criticality: str = "normal",
) -> None:
    init_dynamic_state_db(db_path)
    created_at = to_iso()

    with closing(connect(db_path)) as connection:
        existing = connection.execute(
            "SELECT created_at FROM dynamic_entities WHERE entity_id = ?",
            (entity_id,),
        ).fetchone()

        connection.execute(
            """
            INSERT INTO dynamic_entities (
                entity_id, entity_type, label, location, criticality, is_active, created_at
            )
            VALUES (?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT(entity_id) DO UPDATE SET
                entity_type = excluded.entity_type,
                label = excluded.label,
                location = excluded.location,
                criticality = excluded.criticality,
                is_active = 1,
                created_at = dynamic_entities.created_at
            """,
            (
                entity_id,
                entity_type,
                label,
                location,
                criticality,
                existing["created_at"] if existing else created_at,
            ),
        )
        connection.commit()


def update_latest_state(
    db_path: str | Path | None,
    entity_id: str,
    status: str,
    value: dict[str, Any] | None = None,
    confidence: float = 1.0,
    observed_at: datetime | None = None,
    source: str = "demo_simulator",
    notes: str | None = None,
    event_type: str = "state_update",
) -> None:
    init_dynamic_state_db(db_path)
    observed_at_iso = to_iso(observed_at)
    updated_at_iso = to_iso()
    payload_json = json_dumps(value)

    with closing(connect(db_path)) as connection:
        existing = connection.execute(
            "SELECT status FROM latest_states WHERE entity_id = ?",
            (entity_id,),
        ).fetchone()
        previous_status = existing["status"] if existing else None

        connection.execute(
            """
            INSERT INTO latest_states (
                entity_id, status, value_json, confidence, observed_at, source, notes, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(entity_id) DO UPDATE SET
                status = excluded.status,
                value_json = excluded.value_json,
                confidence = excluded.confidence,
                observed_at = excluded.observed_at,
                source = excluded.source,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                entity_id,
                status,
                payload_json,
                confidence,
                observed_at_iso,
                source,
                notes,
                updated_at_iso,
            ),
        )

        connection.execute(
            """
            INSERT INTO state_events (
                entity_id, event_type, previous_status, new_status, payload_json, source, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entity_id,
                event_type,
                previous_status,
                status,
                payload_json,
                source,
                updated_at_iso,
            ),
        )
        connection.commit()


def _row_to_state(
    row: sqlite3.Row,
    *,
    max_age_seconds: int = DEFAULT_MAX_AGE_SECONDS,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or utc_now()
    observed_at = parse_iso(row["observed_at"])
    age_seconds = max(0.0, (now - observed_at).total_seconds())
    is_stale = age_seconds > max_age_seconds

    return {
        "entity_id": row["entity_id"],
        "entity_type": row["entity_type"],
        "label": row["label"],
        "location": row["location"],
        "criticality": row["criticality"],
        "status": row["status"],
        "value": json_loads(row["value_json"]),
        "confidence": row["confidence"],
        "observed_at": row["observed_at"],
        "source": row["source"],
        "notes": row["notes"],
        "updated_at": row["updated_at"],
        "age_seconds": age_seconds,
        "max_age_seconds": max_age_seconds,
        "freshness": "stale" if is_stale else "fresh",
        "is_stale": is_stale,
    }


def get_latest_state(
    db_path: str | Path | None,
    entity_id: str,
    max_age_seconds: int = DEFAULT_MAX_AGE_SECONDS,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    init_dynamic_state_db(db_path)

    with closing(connect(db_path)) as connection:
        row = connection.execute(
            """
            SELECT
                e.entity_id,
                e.entity_type,
                e.label,
                e.location,
                e.criticality,
                s.status,
                s.value_json,
                s.confidence,
                s.observed_at,
                s.source,
                s.notes,
                s.updated_at
            FROM dynamic_entities e
            JOIN latest_states s ON e.entity_id = s.entity_id
            WHERE e.entity_id = ?
            """,
            (entity_id,),
        ).fetchone()

    if row is None:
        return {
            "entity_id": entity_id,
            "status": "unknown",
            "value": {},
            "confidence": 0.0,
            "freshness": "unknown",
            "is_stale": True,
            "reason": "state_not_found",
        }

    return _row_to_state(row, max_age_seconds=max_age_seconds, now=now)


def list_latest_states(
    db_path: str | Path | None,
    max_age_seconds: int = DEFAULT_MAX_AGE_SECONDS,
    *,
    entity_type: str | None = None,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    init_dynamic_state_db(db_path)

    query = """
        SELECT
            e.entity_id,
            e.entity_type,
            e.label,
            e.location,
            e.criticality,
            s.status,
            s.value_json,
            s.confidence,
            s.observed_at,
            s.source,
            s.notes,
            s.updated_at
        FROM dynamic_entities e
        JOIN latest_states s ON e.entity_id = s.entity_id
        WHERE e.is_active = 1
    """
    params: tuple[Any, ...] = ()

    if entity_type is not None:
        query += " AND e.entity_type = ?"
        params = (entity_type,)

    query += " ORDER BY e.entity_type, e.entity_id"

    with closing(connect(db_path)) as connection:
        rows = connection.execute(query, params).fetchall()

    return [
        _row_to_state(row, max_age_seconds=max_age_seconds, now=now)
        for row in rows
    ]


def list_state_events(
    db_path: str | Path | None,
    *,
    entity_id: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    init_dynamic_state_db(db_path)

    query = """
        SELECT
            event_id,
            entity_id,
            event_type,
            previous_status,
            new_status,
            payload_json,
            source,
            created_at
        FROM state_events
    """
    params: list[Any] = []

    if entity_id is not None:
        query += " WHERE entity_id = ?"
        params.append(entity_id)

    query += " ORDER BY event_id DESC LIMIT ?"
    params.append(limit)

    with closing(connect(db_path)) as connection:
        rows = connection.execute(query, tuple(params)).fetchall()

    return [
        {
            "event_id": row["event_id"],
            "entity_id": row["entity_id"],
            "event_type": row["event_type"],
            "previous_status": row["previous_status"],
            "new_status": row["new_status"],
            "payload": json_loads(row["payload_json"]),
            "source": row["source"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]
