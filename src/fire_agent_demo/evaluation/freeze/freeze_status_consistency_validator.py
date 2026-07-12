"""Cross-check artifact validation, publish transaction, and freeze completion status."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_freeze_status_consistency(
    *,
    paper_manifest: dict[str, Any] | None = None,
    freeze_run_status: dict[str, Any] | None = None,
    publish_status: dict[str, Any] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    paper = paper_manifest or {}
    freeze = freeze_run_status or {}
    publish = publish_status or {}

    paper_tx = paper.get("transaction_id")
    freeze_tx = freeze.get("transaction_id")
    publish_tx = publish.get("transaction_id")
    tx_ids = {value for value in (paper_tx, freeze_tx, publish_tx) if value}
    if len(tx_ids) > 1:
        errors.append(
            f"transaction_id mismatch across status files: {sorted(tx_ids)!r}"
        )

    freeze_status = str(freeze.get("freeze_status") or "")
    freeze_completion = str(
        paper.get("freeze_completion_status") or freeze.get("freeze_completion_status") or ""
    )
    publish_state = str(
        paper.get("publish_status") or freeze.get("publish_status") or publish.get("publish_status") or ""
    )
    cleanup_warning = bool(
        publish.get("cleanup_warning") or freeze.get("cleanup_warning")
    )
    lock_warning = bool(publish.get("lock_warning") or freeze.get("lock_warning"))
    publish_completed = bool(
        publish.get("publish_completed") or freeze.get("publish_completed")
    )
    formal_modified = bool(
        publish.get("formal_artifacts_modified") or freeze.get("formal_artifacts_modified")
    )
    rollback_failed = publish_state == "rollback_failed"

    if freeze_status == "passed" and publish_state not in {"passed", ""}:
        errors.append("freeze passed but publish_status is not passed")
    if cleanup_warning and freeze_status not in {"failed_cleanup", "failed"}:
        if freeze_completion != "failed_cleanup":
            errors.append("cleanup_warning requires failed_cleanup completion status")
    if lock_warning and freeze_status != "failed_lock_cleanup":
        errors.append("lock_warning requires freeze_status=failed_lock_cleanup")
    if publish_state == "rolled_back" and formal_modified and not rollback_failed:
        errors.append("rolled_back publish must not leave formal_artifacts_modified=true")
    if publish_completed and publish_state.startswith("passed") and not formal_modified:
        errors.append("publish completed passed requires formal_artifacts_modified=true")
    if lock_warning and publish.get("lock_released") is True:
        errors.append("lock_warning requires lock_released=false")

    return {
        "freeze_status_consistency_passed": not errors,
        "status": "passed" if not errors else "failed",
        "errors": errors,
    }


def validate_freeze_status_consistency_paths(
    *,
    paper_manifest_path: Path | None,
    freeze_run_status_path: Path | None,
    publish_status_path: Path | None,
) -> dict[str, Any]:
    import json

    def _load(path: Path | None) -> dict[str, Any] | None:
        if path is None or not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    return validate_freeze_status_consistency(
        paper_manifest=(_load(paper_manifest_path) or {}),
        freeze_run_status=(_load(freeze_run_status_path) or {}),
        publish_status=(_load(publish_status_path) or {}),
    )
