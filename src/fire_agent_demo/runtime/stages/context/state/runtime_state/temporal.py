"""Temporal event-sourced dynamic state with in-memory, SQLite and replay backends."""

from __future__ import annotations

import json
import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    return parsed.astimezone(timezone.utc)


def validate_observation(observation: dict[str, Any], *, now: datetime | None = None) -> list[str]:
    errors: list[str] = []
    for key in ("state_id", "observation_id", "entity_id", "entity_type", "status", "observed_at", "received_at", "source", "source_type", "review_status"):
        if not str(observation.get(key) or "").strip():
            errors.append(f"{key} is required")
    for key in ("observed_at", "received_at"):
        try:
            parsed = parse_timestamp(str(observation.get(key) or ""))
            if key == "observed_at" and parsed > (now or datetime.now(timezone.utc)):
                errors.append("observed_at is in the future")
        except ValueError:
            errors.append(f"{key} must be an ISO timezone-aware timestamp")
    for key in ("source_reliability", "confidence"):
        try:
            value = float(observation.get(key))
            if not 0 <= value <= 1:
                errors.append(f"{key} must be in [0,1]")
        except (TypeError, ValueError):
            errors.append(f"{key} must be numeric")
    try:
        if int(observation.get("ttl_seconds")) <= 0:
            errors.append("ttl_seconds must be positive")
    except (TypeError, ValueError):
        errors.append("ttl_seconds must be an integer")
    if observation.get("review_status") not in {"verified", "unverified", "rejected"}:
        errors.append("invalid review_status")
    return sorted(set(errors))


def with_freshness(observation: dict[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
    result = dict(observation)
    try:
        age = ((now or datetime.now(timezone.utc)) - parse_timestamp(str(result["observed_at"]))).total_seconds()
        result["age_seconds"] = max(0.0, age)
        result["is_stale"] = age > int(result.get("ttl_seconds") or 0)
        result["freshness"] = max(0.0, 1 - age / max(int(result.get("ttl_seconds") or 1), 1))
    except (KeyError, TypeError, ValueError):
        result["is_stale"] = True
        result["freshness"] = 0.0
    return result


class InMemoryObservationStore:
    def __init__(self) -> None:
        self._observations: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []

    def append(self, observation: dict[str, Any]) -> None:
        errors = validate_observation(observation)
        if errors:
            raise ValueError("; ".join(errors))
        observation_id = str(observation["observation_id"])
        if observation_id in self._observations:
            raise ValueError("duplicate observation_id")
        self._observations[observation_id] = dict(observation)
        self._order.append(observation_id)

    def history(self, entity_id: str) -> list[dict[str, Any]]:
        return [dict(self._observations[item]) for item in self._order if self._observations[item]["entity_id"] == entity_id]

    def all(self) -> list[dict[str, Any]]:
        return [dict(self._observations[item]) for item in self._order]


class SQLiteObservationStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.connection = sqlite3.connect(self.path)
        self.connection.execute("CREATE TABLE IF NOT EXISTS temporal_observations (observation_id TEXT PRIMARY KEY, entity_id TEXT NOT NULL, observed_at TEXT NOT NULL, payload_json TEXT NOT NULL)")
        self.connection.commit()

    def append(self, observation: dict[str, Any]) -> None:
        errors = validate_observation(observation)
        if errors:
            raise ValueError("; ".join(errors))
        try:
            self.connection.execute("INSERT INTO temporal_observations VALUES (?, ?, ?, ?)", (observation["observation_id"], observation["entity_id"], observation["observed_at"], json.dumps(observation, ensure_ascii=False, sort_keys=True)))
            self.connection.commit()
        except sqlite3.IntegrityError as exc:
            raise ValueError("duplicate observation_id") from exc

    def history(self, entity_id: str) -> list[dict[str, Any]]:
        rows = self.connection.execute("SELECT payload_json FROM temporal_observations WHERE entity_id=? ORDER BY observed_at, observation_id", (entity_id,)).fetchall()
        result = []
        for (payload,) in rows:
            try:
                item = json.loads(payload)
            except json.JSONDecodeError as exc:
                raise ValueError("corrupted temporal observation row") from exc
            if not isinstance(item, dict):
                raise ValueError("corrupted temporal observation row")
            result.append(item)
        return result

    def all(self) -> list[dict[str, Any]]:
        rows = self.connection.execute("SELECT payload_json FROM temporal_observations ORDER BY observed_at, observation_id").fetchall()
        return [json.loads(row[0]) for row in rows]


class ReplayObservationStore(InMemoryObservationStore):
    def __init__(self, observations: Iterable[dict[str, Any]]) -> None:
        super().__init__()
        self._pending = sorted((dict(item) for item in observations), key=lambda item: (item.get("received_at", ""), item.get("observation_id", "")))

    def replay_until(self, received_at: str) -> int:
        threshold = parse_timestamp(received_at)
        applied, remaining = [], []
        for item in self._pending:
            if parse_timestamp(str(item["received_at"])) <= threshold:
                self.append(item)
                applied.append(item)
            else:
                remaining.append(item)
        self._pending = remaining
        return len(applied)


def materialize_current_state(store: Any, *, now: datetime | None = None) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    observations = store.all()
    superseded_ids = {
        str(item.get("supersedes_state_id"))
        for item in observations
        if item.get("supersedes_state_id")
    }
    for observation in observations:
        if observation.get("review_status") == "rejected" or str(observation.get("state_id")) in superseded_ids:
            continue
        grouped.setdefault(str(observation["entity_id"]), []).append(observation)
    current = {}
    for entity_id, observations in grouped.items():
        ordered = sorted(observations, key=lambda item: (parse_timestamp(str(item["observed_at"])), str(item["observation_id"])))
        current[entity_id] = with_freshness(ordered[-1], now=now)
    return current


def adapt_snapshot_to_observations(
    snapshot: dict[str, Any], *, now: datetime | None = None
) -> list[dict[str, Any]]:
    """Convert legacy route/sensor/equipment/resource/occupancy snapshots."""
    now = now or datetime.now(timezone.utc)
    timestamp = str(snapshot.get("timestamp") or now.isoformat())
    source = str(snapshot.get("_source_file") or snapshot.get("snapshot_id") or "legacy_snapshot")
    observations = [
        dict(item)
        for item in snapshot.get("observations", [])
        if isinstance(item, dict)
    ]
    sections = {
        "routes": "route", "sensors": "sensor", "equipment": "equipment",
        "resources": "resource", "occupancy": "occupancy",
    }
    for section, entity_type in sections.items():
        values = snapshot.get(section)
        if not isinstance(values, dict):
            continue
        for entity_id, raw in sorted(values.items()):
            if not isinstance(raw, dict):
                continue
            observed_at = str(raw.get("observed_at") or raw.get("updated_at") or timestamp)
            received_at = str(raw.get("received_at") or observed_at)
            status = raw.get("status")
            if status is None and isinstance(raw.get("value"), str):
                status = raw.get("value")
            status = str(status or "unknown")
            digest = hashlib.sha256(
                json.dumps([source, section, entity_id, observed_at, status], ensure_ascii=False, sort_keys=True).encode()
            ).hexdigest()[:16].upper()
            observations.append({
                "state_id": str(raw.get("state_id") or f"STATE_{digest}"),
                "observation_id": str(raw.get("observation_id") or f"OBS_{digest}"),
                "entity_id": str(entity_id), "entity_type": entity_type,
                "status": status, "value": dict(raw), "observed_at": observed_at,
                "received_at": received_at, "source": str(raw.get("source") or source),
                "source_type": str(raw.get("source_type") or "legacy_snapshot"),
                "source_reliability": float(raw.get("source_reliability") if raw.get("source_reliability") is not None else 0.5),
                "confidence": float(raw.get("confidence") if raw.get("confidence") is not None else 0.5),
                "ttl_seconds": int(raw.get("ttl_seconds") or 300),
                "supersedes_state_id": raw.get("supersedes_state_id"),
                "conflicts_with": list(raw.get("conflicts_with") or []),
                "review_status": str(raw.get("review_status") or "unverified"),
                "notes": str(raw.get("notes") or "untrusted legacy snapshot data"),
            })
    return observations


def materialized_state_to_snapshot(
    current: dict[str, dict[str, Any]], *, source_snapshot: dict[str, Any] | None = None
) -> dict[str, Any]:
    snapshot = {
        "routes": {}, "sensors": {}, "equipment": {}, "resources": {}, "occupancy": {},
        "snapshot_id": (source_snapshot or {}).get("snapshot_id", "temporal_materialized"),
        "_source_file": (source_snapshot or {}).get("_source_file"),
        "_source_backend": (source_snapshot or {}).get("_source_backend", "temporal"),
    }
    section_by_type = {"route": "routes", "sensor": "sensors", "equipment": "equipment", "resource": "resources", "occupancy": "occupancy"}
    for entity_id, observation in current.items():
        section = section_by_type.get(str(observation.get("entity_type")))
        if not section:
            continue
        value = dict(observation.get("value") or {})
        temporal_metadata = {key: observation.get(key) for key in (
            "state_id", "observation_id", "entity_id", "entity_type", "status",
            "observed_at", "received_at", "source", "source_reliability", "confidence",
            "ttl_seconds", "review_status", "is_stale", "freshness", "conflicts_with",
        )}
        # Legacy sensor snapshots often expose measurements without a generic
        # status. Keep that shape so downstream benchmark adapters preserve the
        # structured sensor value instead of collapsing it to "unknown".
        if observation.get("entity_type") == "sensor" and "status" not in value and "value" not in value:
            temporal_metadata.pop("status", None)
        value.update(temporal_metadata)
        snapshot[section][entity_id] = value
    return snapshot


def temporal_resource_health(observations: list[dict[str, Any]], current: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "observation_count": len(observations), "current_state_count": len(current),
        "stale_count": sum(bool(item.get("is_stale")) for item in current.values()),
        "conflict_count": sum(bool(item.get("conflicts_with")) for item in current.values()),
        "invalid_observation_count": sum(bool(validate_observation(item)) for item in observations),
        "source_reliability_completeness": sum(item.get("source_reliability") is not None for item in observations) / len(observations) if observations else 0.0,
        "provenance_completeness": sum(bool(item.get("source")) for item in observations) / len(observations) if observations else 0.0,
    }
