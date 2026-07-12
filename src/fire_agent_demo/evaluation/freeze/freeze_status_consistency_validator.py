"""Cross-check artifact validation, publish transaction, and freeze completion status."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _paper_transaction_id(paper: dict[str, Any]) -> str | None:
    value = paper.get("publish_transaction_id") or paper.get("transaction_id")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _non_empty_tx(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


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

    paper_tx = _paper_transaction_id(paper)
    freeze_tx = _non_empty_tx(freeze.get("transaction_id"))
    publish_tx = _non_empty_tx(publish.get("transaction_id"))

    publish_state = str(
        publish.get("publish_status")
        or freeze.get("publish_status")
        or paper.get("publish_status")
        or ""
    )
    publish_started = publish_state not in {"", "not_started", "failed_preflight"}

    if publish_started:
        required_ids = {
            "paper": paper_tx,
            "publish": publish_tx,
            "freeze": freeze_tx,
        }
        for name, value in required_ids.items():
            if not value:
                errors.append(f"{name} transaction_id missing")
        tx_values = [value for value in required_ids.values() if value]
        if len(set(tx_values)) > 1:
            errors.append(
                f"transaction_id mismatch across status files: {sorted(set(tx_values))!r}"
            )

    freeze_status = str(freeze.get("freeze_status") or "")
    freeze_completion = str(
        freeze.get("freeze_completion_status")
        or paper.get("freeze_completion_status")
        or ""
    )
    artifact_validation = str(paper.get("artifact_validation_status") or "")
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
    exit_code = freeze.get("exit_code")
    rollback_failed = publish_state == "rollback_failed"

    if publish_state == "passed":
        if artifact_validation != "passed":
            errors.append("publish passed requires artifact_validation_status=passed")
        if not publish_completed:
            errors.append("publish passed requires publish_completed=true")
        if not formal_modified:
            errors.append("publish passed requires formal_artifacts_modified=true")
        if not post_publish_validation_passed:
            errors.append("publish passed requires post_publish_validation_passed=true")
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
        if exit_code not in {0, "0"}:
            errors.append("freeze passed requires exit_code=0")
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
    if freeze_status == "failed_status_consistency":
        if freeze_completion != "failed_status_consistency":
            errors.append(
                "failed_status_consistency requires matching freeze_completion_status"
            )
    if freeze_completion and freeze_status and freeze_completion != freeze_status:
        allowed_pairs = {
            ("pending", "pending"),
            ("failed", "failed"),
            ("passed", "passed"),
            ("failed_cleanup", "failed_cleanup"),
            ("failed_lock_cleanup", "failed_lock_cleanup"),
            ("failed_status_consistency", "failed_status_consistency"),
            ("rollback_failed", "rollback_failed"),
        }
        if (freeze_status, freeze_completion) not in allowed_pairs:
            errors.append(
                f"freeze_completion_status {freeze_completion!r} inconsistent with "
                f"freeze_status {freeze_status!r}"
            )

    return {
        "freeze_status_consistency_passed": not errors,
        "status": "passed" if not errors else "failed",
        "errors": errors,
        "transaction_id": paper_tx or publish_tx or freeze_tx,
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

    paper_path = str(paper_manifest_path).replace("\\", "/") if paper_manifest_path else None
    publish_path = str(publish_status_path).replace("\\", "/") if publish_status_path else None
    freeze_path = (
        str(freeze_run_status_path).replace("\\", "/") if freeze_run_status_path else None
    )

    result = validate_freeze_status_consistency(
        paper_manifest=(_load(paper_manifest_path) or {}),
        freeze_run_status=(_load(freeze_run_status_path) or {}),
        publish_status=(_load(publish_status_path) or {}),
    )
    result["validated_from_disk"] = True
    result["checked_paths"] = {
        "paper_manifest": paper_path,
        "publish_status": publish_path,
        "freeze_run_status": freeze_path,
    }
    return result


def write_freeze_completion_receipt(
    path: Path,
    *,
    transaction_id: str,
    artifact_manifest_path: Path,
    publish_status_path: Path,
    freeze_run_status_path: Path,
    consistency_path: Path,
    freeze_status_consistency_passed: bool,
    freeze_completion_status: str,
    source_commit_sha: str,
) -> dict[str, Any]:
    payload = {
        "schema_version": "fireagent-freeze-completion-receipt-v1",
        "transaction_id": transaction_id,
        "artifact_manifest_path": str(artifact_manifest_path).replace("\\", "/"),
        "publish_status_path": str(publish_status_path).replace("\\", "/"),
        "freeze_run_status_path": str(freeze_run_status_path).replace("\\", "/"),
        "freeze_status_consistency_path": str(consistency_path).replace("\\", "/"),
        "freeze_status_consistency_passed": freeze_status_consistency_passed,
        "freeze_completion_status": freeze_completion_status,
        "source_commit_sha": source_commit_sha,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload
