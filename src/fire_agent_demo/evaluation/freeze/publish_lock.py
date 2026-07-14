"""Repo-level publish lock to prevent concurrent freeze publishes."""

from __future__ import annotations

import json
import os
import socket
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_LOCK_PATH = Path("outputs/.fireagent_freeze_publish.lock")


@dataclass(frozen=True)
class PublishLockInfo:
    transaction_id: str
    pid: int
    hostname: str
    started_at: str
    source_commit_sha: str | None


@dataclass
class PublishLockResult:
    acquired: bool
    lock_path: str
    released: bool = False
    release_error: str | None = None
    existing: PublishLockInfo | None = None
    error: str | None = None


def _lock_payload(
    *,
    transaction_id: str,
    source_commit_sha: str | None,
) -> dict[str, Any]:
    return {
        "transaction_id": transaction_id,
        "pid": os.getpid(),
        "hostname": socket.gethostname(),
        "started_at": datetime.now(timezone.utc).isoformat(),
        "source_commit_sha": source_commit_sha,
    }


def read_publish_lock(lock_path: Path) -> PublishLockInfo | None:
    if not lock_path.is_file():
        return None
    try:
        payload = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    return PublishLockInfo(
        transaction_id=str(payload.get("transaction_id") or ""),
        pid=int(payload.get("pid") or 0),
        hostname=str(payload.get("hostname") or ""),
        started_at=str(payload.get("started_at") or ""),
        source_commit_sha=(
            str(payload["source_commit_sha"])
            if payload.get("source_commit_sha")
            else None
        ),
    )


def acquire_publish_lock(
    *,
    lock_path: Path,
    transaction_id: str,
    source_commit_sha: str | None = None,
) -> PublishLockResult:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    payload = _lock_payload(
        transaction_id=transaction_id,
        source_commit_sha=source_commit_sha,
    )
    try:
        with lock_path.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return PublishLockResult(acquired=True, lock_path=str(lock_path).replace("\\", "/"))
    except FileExistsError:
        existing = read_publish_lock(lock_path)
        return PublishLockResult(
            acquired=False,
            lock_path=str(lock_path).replace("\\", "/"),
            existing=existing,
            error="publish lock already held",
        )
    except OSError as exc:
        return PublishLockResult(
            acquired=False,
            lock_path=str(lock_path).replace("\\", "/"),
            error=f"failed to acquire publish lock: {exc}",
        )


def release_publish_lock(
    *,
    lock_path: Path,
    transaction_id: str,
) -> PublishLockResult:
    if not lock_path.is_file():
        return PublishLockResult(
            acquired=False,
            lock_path=str(lock_path).replace("\\", "/"),
            released=True,
        )
    existing = read_publish_lock(lock_path)
    if existing is None:
        return PublishLockResult(
            acquired=False,
            lock_path=str(lock_path).replace("\\", "/"),
            release_error="lock file unreadable",
        )
    if existing.transaction_id != transaction_id:
        return PublishLockResult(
            acquired=False,
            lock_path=str(lock_path).replace("\\", "/"),
            release_error=(
                f"refusing to release lock owned by transaction {existing.transaction_id}"
            ),
        )
    try:
        lock_path.unlink()
        return PublishLockResult(
            acquired=True,
            lock_path=str(lock_path).replace("\\", "/"),
            released=True,
        )
    except OSError as exc:
        return PublishLockResult(
            acquired=True,
            lock_path=str(lock_path).replace("\\", "/"),
            released=False,
            release_error=str(exc),
        )
