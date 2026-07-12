"""Cross-check artifact validation, publish transaction, and freeze completion status."""

from __future__ import annotations

import json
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
    lock_released = bool(
        publish.get("lock_released")
        if "lock_released" in publish
        else freeze.get("lock_released", True)
    )
    post_publish_validation_passed = bool(
        publish.get("post_publish_validation_passed")
        or freeze.get("post_publish_validation_passed")
    )
    rollback_failed = publish_state == "rollback_failed"

    if publish_state == "passed":
        if not publish_completed:
            errors.append("publish passed requires publish_completed=true")
        if not formal_modified:
            errors.append("publish passed requires formal_artifacts_modified=true")
    if publish_completed and publish_state.startswith("passed") and not formal_modified:
        errors.append("publish completed passed requires formal_artifacts_modified=true")
    if freeze_status == "passed":
        if publish_state != "passed":
            errors.append("freeze passed but publish_status is not passed")
        if not lock_released:
            errors.append("freeze passed requires lock_released=true")
        if cleanup_warning:
            errors.append("freeze passed requires cleanup_warning=false")
        if lock_warning:
            errors.append("freeze passed requires lock_warning=false")
    if cleanup_warning and freeze_status not in {"failed_cleanup", "failed"}:
        if freeze_completion != "failed_cleanup":
            errors.append("cleanup_warning requires failed_cleanup completion status")
    if lock_warning and freeze_status != "failed_lock_cleanup":
        errors.append("lock_warning requires freeze_status=failed_lock_cleanup")
    if publish_state == "rolled_back" and formal_modified and not rollback_failed:
        errors.append("rolled_back publish must not leave formal_artifacts_modified=true")
    if lock_warning and lock_released:
        errors.append("lock_warning requires lock_released=false")
    if freeze_status == "failed_lock_cleanup" and lock_released:
        errors.append("failed_lock_cleanup requires lock_released=false")
    if freeze_status == "failed_cleanup" and not cleanup_warning:
        errors.append("failed_cleanup requires cleanup_warning=true")
    if (
        publish_state == "passed"
        and publish_completed
        and post_publish_validation_passed
        and lock_released
        and not cleanup_warning
        and not lock_warning
        and freeze_status not in {"passed", "pending", ""}
        and freeze_status.startswith("failed")
        and freeze_status != "failed_status_consistency"
    ):
        pass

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
    def _load(path: Path | None) -> dict[str, Any] | None:
        if path is None or not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    return validate_freeze_status_consistency(
        paper_manifest=(_load(paper_manifest_path) or {}),
        freeze_run_status=(_load(freeze_run_status_path) or {}),
        publish_status=(_load(publish_status_path) or {}),
    )
