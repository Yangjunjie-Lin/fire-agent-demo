from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.foundation.review_queue import apply_human_review_decision, load_review_queue


class ReviewService:
    def __init__(self, repo_root: Path): self.repo_root = Path(repo_root).resolve()

    def list(self, review_queue_path: Path | str, *, status: str | None = None) -> list[dict[str, Any]]:
        path = self._resolve(review_queue_path)
        records = load_review_queue(path)
        return [item for item in records if status is None or item.get("status") == status]

    def decide(self, review_queue_path: Path | str, *, candidate_id: str, decision: str, reviewer: str, notes: str = "", apply: bool = False) -> dict[str, Any]:
        if not reviewer.strip(): raise ValueError("reviewer is required")
        path = self._resolve(review_queue_path)
        current = load_review_queue(path)
        updated = apply_human_review_decision(current, candidate_id=candidate_id, decision=decision, reviewer=reviewer, review_notes=notes)
        preview = {"candidate_id": candidate_id, "decision": decision, "reviewer": reviewer, "apply": apply, "dry_run": not apply, "approved_for_ingestion": decision == "approved", "processed_assets_modified": False, "kg_rebuilt": False}
        if not apply: return preview
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup_dir = self.repo_root / "outputs" / "resource_admin" / "backups"
        audit_path = self.repo_root / "outputs" / "resource_admin" / "audit" / "review_actions.jsonl"
        backup_dir.mkdir(parents=True, exist_ok=True); audit_path.parent.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"{path.stem}.{timestamp}.jsonl"
        shutil.copy2(path, backup_path)
        serialized = "".join(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n" for item in updated)
        temporary_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False) as stream:
                temporary_name = stream.name; stream.write(serialized); stream.flush(); os.fsync(stream.fileno())
            os.replace(temporary_name, path)
            temporary_name = None
            verified = load_review_queue(path)
            target = next((item for item in verified if item.get("candidate_id") == candidate_id), None)
            if target is None or target.get("status") != decision: raise RuntimeError("review queue verification failed after atomic replace")
        finally:
            if temporary_name and Path(temporary_name).exists(): Path(temporary_name).unlink()
        audit = {**preview, "timestamp": datetime.now(timezone.utc).isoformat(), "review_queue_path": self._relative(path), "backup_path": self._relative(backup_path), "automatic_approval": False}
        with audit_path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(audit, ensure_ascii=False, sort_keys=True) + "\n"); stream.flush(); os.fsync(stream.fileno())
        return {**audit, "dry_run": False, "audit_path": self._relative(audit_path)}

    def _resolve(self, path: Path | str) -> Path:
        value = Path(path); return value.resolve() if value.is_absolute() else (self.repo_root / value).resolve()
    def _relative(self, path: Path) -> str:
        try: return path.relative_to(self.repo_root).as_posix()
        except ValueError: return path.as_posix()
