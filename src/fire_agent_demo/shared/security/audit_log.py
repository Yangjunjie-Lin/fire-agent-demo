from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fire_agent_demo.shared.security.crypto_auth import canonical_json_bytes


AUDIT_VERSION = "audit_log_v1"
GENESIS_HASH = "0" * 64


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_hex_bytes(data: bytes) -> str:
    import hashlib

    return hashlib.sha256(data).hexdigest()


def hash_json(data: Any) -> str:
    return sha256_hex_bytes(canonical_json_bytes(data))


def normalize_stage_name(stage: str) -> str:
    return stage.strip().lower().replace(" ", "_")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []

    records: list[dict[str, Any]] = []

    with path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue

            records.append(json.loads(line))

    return records


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False, sort_keys=True))
            file.write("\n")


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False, sort_keys=True))
        file.write("\n")


def build_event_core(
    *,
    event_id: str,
    timestamp: str,
    stage: str,
    actor: str,
    action: str,
    input_hash: str | None,
    output_hash: str | None,
    previous_event_hash: str,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "audit_version": AUDIT_VERSION,
        "event_id": event_id,
        "timestamp": timestamp,
        "stage": normalize_stage_name(stage),
        "actor": actor,
        "action": action,
        "input_hash": input_hash,
        "output_hash": output_hash,
        "previous_event_hash": previous_event_hash,
        "metadata": metadata or {},
    }


def compute_event_hash(event_core: dict[str, Any]) -> str:
    return hash_json(event_core)


def build_audit_event(
    *,
    stage: str,
    actor: str,
    action: str,
    input_payload: Any | None = None,
    output_payload: Any | None = None,
    previous_event_hash: str = GENESIS_HASH,
    metadata: dict[str, Any] | None = None,
    event_id: str | None = None,
    timestamp: str | None = None,
) -> dict[str, Any]:
    input_hash = hash_json(input_payload) if input_payload is not None else None
    output_hash = hash_json(output_payload) if output_payload is not None else None

    event_core = build_event_core(
        event_id=event_id or str(uuid4()),
        timestamp=timestamp or utc_now_iso(),
        stage=stage,
        actor=actor,
        action=action,
        input_hash=input_hash,
        output_hash=output_hash,
        previous_event_hash=previous_event_hash,
        metadata=metadata,
    )

    return {
        **event_core,
        "event_hash": compute_event_hash(event_core),
    }


def get_last_event_hash(path: Path) -> str:
    events = read_jsonl(path)

    if not events:
        return GENESIS_HASH

    return str(events[-1].get("event_hash", GENESIS_HASH))


def append_audit_event(
    path: Path,
    *,
    stage: str,
    actor: str,
    action: str,
    input_payload: Any | None = None,
    output_payload: Any | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    previous_hash = get_last_event_hash(path)

    event = build_audit_event(
        stage=stage,
        actor=actor,
        action=action,
        input_payload=input_payload,
        output_payload=output_payload,
        previous_event_hash=previous_hash,
        metadata=metadata,
    )

    append_jsonl(path, event)
    return event


def strip_event_hash(event: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in event.items()
        if key != "event_hash"
    }


def verify_event_hash(event: dict[str, Any]) -> dict[str, Any]:
    if "event_hash" not in event:
        return {
            "valid": False,
            "reason": "missing_event_hash",
            "expected_event_hash": None,
            "actual_event_hash": None,
        }

    event_core = strip_event_hash(event)
    expected_hash = compute_event_hash(event_core)
    actual_hash = event.get("event_hash")

    if expected_hash != actual_hash:
        return {
            "valid": False,
            "reason": "event_hash_mismatch",
            "expected_event_hash": expected_hash,
            "actual_event_hash": actual_hash,
        }

    return {
        "valid": True,
        "reason": "ok",
        "expected_event_hash": expected_hash,
        "actual_event_hash": actual_hash,
    }


def verify_audit_chain(path: Path) -> dict[str, Any]:
    events = read_jsonl(path)

    if not events:
        return {
            "valid": True,
            "reason": "empty_audit_log",
            "event_count": 0,
            "failed_event_index": None,
            "failed_event_id": None,
            "last_event_hash": GENESIS_HASH,
        }

    previous_hash = GENESIS_HASH

    for index, event in enumerate(events):
        event_id = event.get("event_id")

        if event.get("audit_version") != AUDIT_VERSION:
            return {
                "valid": False,
                "reason": "unsupported_audit_version",
                "event_count": len(events),
                "failed_event_index": index,
                "failed_event_id": event_id,
                "last_valid_event_hash": previous_hash,
            }

        if event.get("previous_event_hash") != previous_hash:
            return {
                "valid": False,
                "reason": "previous_event_hash_mismatch",
                "event_count": len(events),
                "failed_event_index": index,
                "failed_event_id": event_id,
                "expected_previous_event_hash": previous_hash,
                "actual_previous_event_hash": event.get("previous_event_hash"),
                "last_valid_event_hash": previous_hash,
            }

        hash_result = verify_event_hash(event)
        if not hash_result["valid"]:
            return {
                "valid": False,
                "reason": hash_result["reason"],
                "event_count": len(events),
                "failed_event_index": index,
                "failed_event_id": event_id,
                "expected_event_hash": hash_result.get("expected_event_hash"),
                "actual_event_hash": hash_result.get("actual_event_hash"),
                "last_valid_event_hash": previous_hash,
            }

        previous_hash = str(event["event_hash"])

    return {
        "valid": True,
        "reason": "ok",
        "event_count": len(events),
        "failed_event_index": None,
        "failed_event_id": None,
        "last_event_hash": previous_hash,
    }


def tamper_audit_log_for_demo(
    source_path: Path,
    target_path: Path,
    *,
    event_index: int = 0,
    field: str = "action",
    value: Any = "tampered_action",
) -> None:
    events = read_jsonl(source_path)

    if not events:
        write_jsonl(target_path, [])
        return

    index = max(0, min(event_index, len(events) - 1))
    events[index][field] = value

    write_jsonl(target_path, events)


class AuditLogger:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def append(
        self,
        *,
        stage: str,
        actor: str,
        action: str,
        input_payload: Any | None = None,
        output_payload: Any | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return append_audit_event(
            self.path,
            stage=stage,
            actor=actor,
            action=action,
            input_payload=input_payload,
            output_payload=output_payload,
            metadata=metadata,
        )

    def read_events(self) -> list[dict[str, Any]]:
        return read_jsonl(self.path)

    def verify(self) -> dict[str, Any]:
        return verify_audit_chain(self.path)