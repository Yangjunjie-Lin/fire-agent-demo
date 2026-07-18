from __future__ import annotations

from pathlib import Path

from fire_agent_demo.shared.paths import PROCESSED_DATA_DIR


DEFAULT_DYNAMIC_STATE_DB_PATH = (
    PROCESSED_DATA_DIR / "4C_dynamic_tools" / "dynamic_state_demo.sqlite"
)


CREATE_DYNAMIC_ENTITIES_SQL = """
CREATE TABLE IF NOT EXISTS dynamic_entities (
    entity_id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    label TEXT NOT NULL,
    location TEXT,
    criticality TEXT DEFAULT 'normal',
    is_active INTEGER DEFAULT 1,
    created_at TEXT NOT NULL
);
"""


CREATE_LATEST_STATES_SQL = """
CREATE TABLE IF NOT EXISTS latest_states (
    entity_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    value_json TEXT,
    confidence REAL DEFAULT 1.0,
    observed_at TEXT NOT NULL,
    source TEXT DEFAULT 'demo_simulator',
    notes TEXT,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(entity_id) REFERENCES dynamic_entities(entity_id)
);
"""


CREATE_STATE_EVENTS_SQL = """
CREATE TABLE IF NOT EXISTS state_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    previous_status TEXT,
    new_status TEXT,
    payload_json TEXT,
    source TEXT DEFAULT 'demo_simulator',
    created_at TEXT NOT NULL,
    FOREIGN KEY(entity_id) REFERENCES dynamic_entities(entity_id)
);
"""


CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_state_events_entity_id_created_at
ON state_events(entity_id, created_at);
"""


SCHEMA_STATEMENTS = (
    CREATE_DYNAMIC_ENTITIES_SQL,
    CREATE_LATEST_STATES_SQL,
    CREATE_STATE_EVENTS_SQL,
    CREATE_INDEX_SQL,
)


def resolve_dynamic_state_db_path(db_path: str | Path | None = None) -> Path:
    return Path(db_path) if db_path is not None else DEFAULT_DYNAMIC_STATE_DB_PATH
