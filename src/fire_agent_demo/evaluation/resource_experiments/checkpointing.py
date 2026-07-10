"""Atomic checkpoint helpers and resume SHA validation."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ResumeMismatchError(RuntimeError):
    """Raised when resume fingerprints do not match the current run."""


RESUME_KEYS = (
    "experiment_config_sha256",
    "resource_bundle_sha256",
    "runtime_config_sha256",
    "dataset_sha256",
    "method",
    "input_llm_mode",
    "agent_llm_mode",
    "shard_count",
    "shard_index",
)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def atomic_write_json(path: Path, payload: Any, *, indent: int | None = 2) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=indent, default=str)
    if indent is not None:
        text += "\n"
    atomic_write_text(path, text)


def atomic_write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    text = "".join(
        json.dumps(row, ensure_ascii=False, default=str) + "\n" for row in rows
    )
    atomic_write_text(path, text)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl_ids(path: Path) -> list[str]:
    if not path.is_file():
        return []
    ids: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if isinstance(row, dict):
            case_id = row.get("case_id")
            if case_id is not None:
                ids.append(str(case_id))
        elif isinstance(row, str):
            ids.append(row)
    return ids


@dataclass
class CheckpointStore:
    """Tracks completed/failed case IDs and persists run_state atomically."""

    run_dir: Path
    fingerprints: dict[str, Any]
    completed_case_ids: list[str] = field(default_factory=list)
    failed_case_ids: list[str] = field(default_factory=list)
    case_order: list[str] = field(default_factory=list)
    warmup_case_ids: list[str] = field(default_factory=list)
    status: str = "running"

    @property
    def run_state_path(self) -> Path:
        return self.run_dir / "run_state.json"

    @property
    def completed_path(self) -> Path:
        return self.run_dir / "completed_case_ids.jsonl"

    @property
    def failed_path(self) -> Path:
        return self.run_dir / "failed_case_ids.jsonl"

    @classmethod
    def create(
        cls,
        run_dir: Path,
        fingerprints: dict[str, Any],
        *,
        case_order: list[str] | None = None,
        warmup_case_ids: list[str] | None = None,
    ) -> CheckpointStore:
        store = cls(
            run_dir=run_dir,
            fingerprints=dict(fingerprints),
            case_order=list(case_order or []),
            warmup_case_ids=list(warmup_case_ids or []),
        )
        store.persist()
        return store

    @classmethod
    def load_for_resume(cls, run_dir: Path, fingerprints: dict[str, Any]) -> CheckpointStore:
        path = run_dir / "run_state.json"
        if not path.is_file():
            raise ResumeMismatchError(f"missing run_state.json for resume: {path}")
        state = read_json(path)
        if not isinstance(state, dict):
            raise ResumeMismatchError("run_state.json must be an object")
        validate_resume_fingerprints(state, fingerprints)
        completed = read_jsonl_ids(run_dir / "completed_case_ids.jsonl")
        failed = read_jsonl_ids(run_dir / "failed_case_ids.jsonl")
        # Prefer lists from run_state when present.
        if isinstance(state.get("completed_case_ids"), list):
            completed = [str(x) for x in state["completed_case_ids"]]
        if isinstance(state.get("failed_case_ids"), list):
            failed = [str(x) for x in state["failed_case_ids"]]
        return cls(
            run_dir=run_dir,
            fingerprints=dict(fingerprints),
            completed_case_ids=completed,
            failed_case_ids=failed,
            case_order=[str(x) for x in (state.get("case_order") or [])],
            warmup_case_ids=[str(x) for x in (state.get("warmup_case_ids") or [])],
            status=str(state.get("status") or "running"),
        )

    def mark_completed(self, case_id: str) -> None:
        if case_id not in self.completed_case_ids:
            self.completed_case_ids.append(case_id)

    def mark_failed(self, case_id: str) -> None:
        if case_id not in self.failed_case_ids:
            self.failed_case_ids.append(case_id)

    def persist(self) -> None:
        payload = {
            **self.fingerprints,
            "status": self.status,
            "completed_case_ids": list(self.completed_case_ids),
            "failed_case_ids": list(self.failed_case_ids),
            "case_order": list(self.case_order),
            "warmup_case_ids": list(self.warmup_case_ids),
            "updated_at": now_utc(),
        }
        atomic_write_json(self.run_state_path, payload)
        atomic_write_jsonl(
            self.completed_path,
            [{"case_id": case_id} for case_id in self.completed_case_ids],
        )
        atomic_write_jsonl(
            self.failed_path,
            [{"case_id": case_id} for case_id in self.failed_case_ids],
        )


def validate_resume_fingerprints(
    previous: dict[str, Any],
    current: dict[str, Any],
) -> None:
    mismatches: list[str] = []
    for key in RESUME_KEYS:
        if previous.get(key) != current.get(key):
            mismatches.append(
                f"{key}: previous={previous.get(key)!r} current={current.get(key)!r}"
            )
    if mismatches:
        raise ResumeMismatchError(
            "resume rejected due to SHA/config mismatch:\n  " + "\n  ".join(mismatches)
        )


def build_resume_fingerprints(
    *,
    experiment_config_sha256: str,
    resource_bundle_sha256: str,
    runtime_config_sha256: str,
    dataset_sha256: str,
    method: str,
    input_llm_mode: str,
    agent_llm_mode: str,
    shard_count: int,
    shard_index: int,
) -> dict[str, Any]:
    return {
        "experiment_config_sha256": experiment_config_sha256,
        "resource_bundle_sha256": resource_bundle_sha256,
        "runtime_config_sha256": runtime_config_sha256,
        "dataset_sha256": dataset_sha256,
        "method": method,
        "input_llm_mode": input_llm_mode,
        "agent_llm_mode": agent_llm_mode,
        "shard_count": shard_count,
        "shard_index": shard_index,
    }
