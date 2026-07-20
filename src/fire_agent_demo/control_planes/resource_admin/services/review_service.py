from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.control_planes.resource_refresh.review_queue import (
    apply_human_review_decision,
    load_review_queue,
)


class ReviewRollbackError(RuntimeError):
    """Raised when both a review write and its mandatory rollback fail."""


def validate_review_queue_path(
    requested_path: Path | str,
    *,
    repo_root: Path,
    allowed_paths: Iterable[Path | str],
) -> Path:
    """Resolve and strictly allowlist a configured repository JSONL path."""

    root = Path(repo_root).resolve()
    requested = Path(requested_path)
    unresolved = requested if requested.is_absolute() else root / requested
    if unresolved.suffix.lower() != ".jsonl":
        raise PermissionError("review queue path must use the .jsonl extension")

    resolved = unresolved.resolve(strict=False)
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise PermissionError("review queue path must remain inside the repository") from exc

    current = root
    for part in relative.parts:
        current = current / part
        if current.exists() and current.is_symlink():
            raise PermissionError("review queue path must not traverse a symbolic link")
    if resolved.exists() and resolved.is_dir():
        raise PermissionError("review queue path must be a file, not a directory")

    allowed_resolved: set[Path] = set()
    for allowed in allowed_paths:
        candidate = Path(allowed)
        candidate = candidate if candidate.is_absolute() else root / candidate
        candidate_resolved = candidate.resolve(strict=False)
        try:
            candidate_resolved.relative_to(root)
        except ValueError as exc:
            raise ValueError(
                f"configured review queue path escapes repository: {allowed}"
            ) from exc
        allowed_resolved.add(candidate_resolved)
    if resolved not in allowed_resolved:
        raise PermissionError("review queue path is not configured in sources.review_queue_paths")
    return resolved


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _atomic_replace_bytes(path: Path, payload: bytes) -> None:
    temporary_name: str | None = None
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.NamedTemporaryFile(
            "wb",
            dir=path.parent,
            prefix=path.name + ".",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary_name = stream.name
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
        temporary_name = None
    finally:
        if temporary_name and Path(temporary_name).exists():
            Path(temporary_name).unlink()


class ReviewService:
    def __init__(
        self,
        repo_root: Path,
        *,
        allowed_review_queue_paths: Iterable[Path | str],
        write_allowed: bool,
    ):
        self.repo_root = Path(repo_root).resolve()
        self.allowed_review_queue_paths = tuple(allowed_review_queue_paths)
        self.write_allowed = bool(write_allowed)

    def _validated_path(self, review_queue_path: Path | str) -> Path:
        return validate_review_queue_path(
            review_queue_path,
            repo_root=self.repo_root,
            allowed_paths=self.allowed_review_queue_paths,
        )

    def list(
        self,
        review_queue_path: Path | str,
        *,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        path = self._validated_path(review_queue_path)
        records = load_review_queue(path)
        return [item for item in records if status is None or item.get("status") == status]

    def decide(
        self,
        review_queue_path: Path | str,
        *,
        candidate_id: str,
        decision: str,
        reviewer: str,
        notes: str = "",
        apply: bool = False,
    ) -> dict[str, Any]:
        if not reviewer.strip():
            raise ValueError("reviewer is required")
        if apply and not self.write_allowed:
            raise PermissionError(
                "review queue writes are disabled by resource-admin safety config"
            )
        path = self._validated_path(review_queue_path)
        current = load_review_queue(path)
        updated = apply_human_review_decision(
            current,
            candidate_id=candidate_id,
            decision=decision,
            reviewer=reviewer,
            review_notes=notes,
        )
        preview = {
            "candidate_id": candidate_id,
            "decision": decision,
            "reviewer": reviewer,
            "apply": apply,
            "dry_run": not apply,
            "approved_for_ingestion": decision == "approved",
            "processed_assets_modified": False,
            "kg_rebuilt": False,
            "write_config_allowed": self.write_allowed,
        }
        if not apply:
            return preview
        original_bytes = path.read_bytes()
        original_sha = _sha256_bytes(original_bytes)
        attempted_bytes = "".join(
            json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n"
            for item in updated
        ).encode("utf-8")
        attempted_sha = _sha256_bytes(attempted_bytes)
        timestamp_key = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup_dir = self.repo_root / "outputs" / "resource_admin" / "backups"
        audit_path = (
            self.repo_root
            / "outputs"
            / "resource_admin"
            / "audit"
            / "review_actions.jsonl"
        )
        backup_path = backup_dir / f"{path.stem}.{timestamp_key}.jsonl"
        _atomic_replace_bytes(backup_path, original_bytes)

        base_audit = {
            **preview,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "review_queue_path": self._relative(path),
            "backup_path": self._relative(backup_path),
            "original_sha256": original_sha,
            "attempted_sha256": attempted_sha,
            "automatic_approval": False,
        }
        try:
            _atomic_replace_bytes(path, attempted_bytes)
            verified = load_review_queue(path)
            target = next(
                (item for item in verified if item.get("candidate_id") == candidate_id),
                None,
            )
            if target is None or target.get("status") != decision:
                raise RuntimeError("review queue verification failed after atomic replace")
            written_sha = _sha256_bytes(path.read_bytes())
            if written_sha != attempted_sha:
                raise RuntimeError("review queue SHA mismatch after atomic replace")
        except Exception as write_error:
            rollback_error: Exception | None = None
            restored_sha: str | None = None
            try:
                backup_bytes = backup_path.read_bytes()
                if _sha256_bytes(backup_bytes) != original_sha:
                    raise RuntimeError("review queue backup SHA does not match original")
                _atomic_replace_bytes(path, backup_bytes)
                restored_sha = _sha256_bytes(path.read_bytes())
                if restored_sha != original_sha:
                    raise RuntimeError("restored review queue SHA does not match original")
            except Exception as exc:
                rollback_error = exc
            failure_audit = {
                **base_audit,
                "action_status": "rollback_failed" if rollback_error else "rolled_back",
                "success": False,
                "failed": True,
                "rolled_back": rollback_error is None,
                "restored_sha256": restored_sha,
                "error": str(write_error),
                "rollback_error": str(rollback_error) if rollback_error else None,
            }
            self._append_audit(audit_path, failure_audit)
            if rollback_error:
                raise ReviewRollbackError(
                    "CRITICAL: review write failed and rollback could not restore original: "
                    f"{rollback_error}"
                ) from write_error
            raise RuntimeError(
                f"review write failed; original queue restored: {write_error}"
            ) from write_error

        audit = {
            **base_audit,
            "action_status": "success",
            "success": True,
            "failed": False,
            "rolled_back": False,
            "restored_sha256": None,
            "error": None,
        }
        self._append_audit(audit_path, audit)
        return {**audit, "dry_run": False, "audit_path": self._relative(audit_path)}

    @staticmethod
    def _append_audit(path: Path, record: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    def _relative(self, path: Path) -> str:
        try:
            return path.relative_to(self.repo_root).as_posix()
        except ValueError:
            return path.as_posix()


__all__ = [
    "ReviewRollbackError",
    "ReviewService",
    "validate_review_queue_path",
]
