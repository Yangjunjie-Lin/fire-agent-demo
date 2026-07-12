"""Cross-check artifact validation, publish transaction, and freeze completion status."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

COMMITTED_PUBLISH_STATUSES = {
    "passed",
    "passed_with_cleanup_warning",
    "passed_with_lock_warning",
    "passed_with_post_commit_warning",
}

UNCOMMITTED_PUBLISH_STATUSES = {
    "failed_preflight",
    "lock_conflict",
    "preparation_failed",
}

ROLLED_BACK_PUBLISH_STATUSES = {
    "rolled_back",
}

ROLLBACK_UNCERTAIN_PUBLISH_STATUSES = {
    "rollback_failed",
}

MIRRORED_BOOL_FIELDS = (
    "publish_completed",
    "formal_artifacts_modified",
    "rollback_attempted",
    "rollback_completed",
    "post_publish_validation_passed",
    "cleanup_warning",
    "lock_warning",
    "lock_released",
)

MIRRORED_STRING_FIELDS = (
    "transaction_id",
    "publish_status",
)

_MISSING = object()


@dataclass(frozen=True)
class StatusFileLoadResult:
    path: str | None
    exists: bool
    readable: bool
    valid_json: bool
    is_object: bool
    payload: dict[str, Any] | None
    error: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "exists": self.exists,
            "readable": self.readable,
            "valid_json": self.valid_json,
            "is_object": self.is_object,
            "error": self.error,
            "paper_manifest_present": self.is_object if self.payload is not None else False,
        }


def _paper_transaction_id(paper: dict[str, Any]) -> str | None:
    value = paper.get("publish_transaction_id")
    if value is None:
        value = paper.get("transaction_id")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _non_empty_tx(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def publish_state_requires_current_paper_transaction_id(
    publish_status: str,
    *,
    publish_completed: bool | None,
    formal_artifacts_modified: bool | None,
) -> bool:
    if publish_status not in COMMITTED_PUBLISH_STATUSES:
        return False
    return publish_completed is True and formal_artifacts_modified is True


def _strict_bool(
    payload: dict[str, Any],
    field: str,
    *,
    errors: list[str],
    source_name: str,
) -> bool | None:
    if field not in payload:
        errors.append(f"{source_name}.{field} missing")
        return None
    value = payload[field]
    if value is not True and value is not False:
        errors.append(f"{source_name}.{field} must be boolean")
        return None
    return value


def _compare_mirrored_field(
    errors: list[str],
    *,
    field: str,
    authoritative: dict[str, Any],
    mirror: dict[str, Any],
    required: bool = True,
) -> None:
    auth_val = authoritative.get(field, _MISSING)
    mir_val = mirror.get(field, _MISSING)
    if auth_val is _MISSING or mir_val is _MISSING:
        if required:
            if auth_val is _MISSING:
                errors.append(f"publish_status.json missing {field}")
            if mir_val is _MISSING:
                errors.append(f"freeze_run_status.json missing {field}")
        return
    if auth_val != mir_val:
        errors.append(
            f"{field} mismatch: publish_status.json={auth_val!r} "
            f"freeze_run_status.json={mir_val!r}"
        )


def _load_status_json(path: Path | None, *, label: str) -> StatusFileLoadResult:
    path_str = str(path).replace("\\", "/") if path is not None else None
    if path is None:
        return StatusFileLoadResult(
            path=path_str,
            exists=False,
            readable=False,
            valid_json=False,
            is_object=False,
            payload=None,
            error=f"{label} path not provided",
        )
    if not path.is_file():
        return StatusFileLoadResult(
            path=path_str,
            exists=False,
            readable=False,
            valid_json=False,
            is_object=False,
            payload=None,
            error=f"{label} file missing",
        )
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        return StatusFileLoadResult(
            path=path_str,
            exists=True,
            readable=False,
            valid_json=False,
            is_object=False,
            payload=None,
            error=f"{label} read error: {exc}",
        )
    if not raw.strip():
        return StatusFileLoadResult(
            path=path_str,
            exists=True,
            readable=True,
            valid_json=False,
            is_object=False,
            payload=None,
            error=f"{label} empty file",
        )
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        return StatusFileLoadResult(
            path=path_str,
            exists=True,
            readable=True,
            valid_json=False,
            is_object=False,
            payload=None,
            error=f"{label} invalid JSON: {exc.msg}",
        )
    if parsed is None:
        return StatusFileLoadResult(
            path=path_str,
            exists=True,
            readable=True,
            valid_json=True,
            is_object=False,
            payload=None,
            error=f"{label} JSON null",
        )
    if not isinstance(parsed, dict):
        return StatusFileLoadResult(
            path=path_str,
            exists=True,
            readable=True,
            valid_json=True,
            is_object=False,
            payload=None,
            error=f"{label} JSON must be object",
        )
    return StatusFileLoadResult(
        path=path_str,
        exists=True,
        readable=True,
        valid_json=True,
        is_object=True,
        payload=parsed,
        error=None,
    )


def validate_freeze_status_consistency(
    *,
    paper_manifest: dict[str, Any] | None = None,
    freeze_run_status: dict[str, Any] | None = None,
    publish_status: dict[str, Any] | None = None,
    paper_manifest_present: bool | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    paper = paper_manifest or {}
    freeze = freeze_run_status or {}
    publish = publish_status or {}
    present = paper_manifest_present if paper_manifest_present is not None else bool(paper)

    if not publish:
        errors.append("publish_status payload missing")
    if not freeze:
        errors.append("freeze_run_status payload missing")

    for field in MIRRORED_STRING_FIELDS:
        _compare_mirrored_field(
            errors,
            field=field,
            authoritative=publish,
            mirror=freeze,
            required=bool(publish and freeze),
        )

    for field in MIRRORED_BOOL_FIELDS:
        auth_bool = _strict_bool(publish, field, errors=errors, source_name="publish_status.json")
        mir_bool = _strict_bool(freeze, field, errors=errors, source_name="freeze_run_status.json")
        if auth_bool is not None and mir_bool is not None and auth_bool != mir_bool:
            errors.append(
                f"{field} mismatch: publish_status.json={auth_bool!r} "
                f"freeze_run_status.json={mir_bool!r}"
            )

    publish_state = str(publish.get("publish_status") or "")
    publish_completed = _strict_bool(
        publish, "publish_completed", errors=errors, source_name="publish_status.json"
    )
    formal_modified = _strict_bool(
        publish,
        "formal_artifacts_modified",
        errors=errors,
        source_name="publish_status.json",
    )
    rollback_completed = _strict_bool(
        publish, "rollback_completed", errors=errors, source_name="publish_status.json"
    )
    post_publish_validation_passed = _strict_bool(
        publish,
        "post_publish_validation_passed",
        errors=errors,
        source_name="publish_status.json",
    )
    cleanup_warning = _strict_bool(
        publish, "cleanup_warning", errors=errors, source_name="publish_status.json"
    )
    lock_warning = _strict_bool(
        publish, "lock_warning", errors=errors, source_name="publish_status.json"
    )
    lock_released = _strict_bool(
        publish, "lock_released", errors=errors, source_name="publish_status.json"
    )

    paper_tx = _paper_transaction_id(paper)
    publish_tx = _non_empty_tx(publish.get("transaction_id"))
    freeze_tx = _non_empty_tx(freeze.get("transaction_id"))

    if publish_tx and freeze_tx and publish_tx != freeze_tx:
        errors.append(
            f"transaction_id mismatch: publish_status.json={publish_tx!r} "
            f"freeze_run_status.json={freeze_tx!r}"
        )
    if not publish_tx:
        errors.append("publish transaction_id missing")
    if not freeze_tx:
        errors.append("freeze transaction_id missing")

    requires_paper_tx = publish_state_requires_current_paper_transaction_id(
        publish_state,
        publish_completed=publish_completed,
        formal_artifacts_modified=formal_modified,
    )
    if requires_paper_tx:
        if not present:
            errors.append("paper_manifest required for committed publish")
        if not paper_tx:
            errors.append("paper transaction_id missing for committed publish")
        elif publish_tx and paper_tx != publish_tx:
            errors.append(
                f"paper transaction_id mismatch: paper={paper_tx!r} publish={publish_tx!r}"
            )

    freeze_status = str(freeze.get("freeze_status") or "")
    freeze_completion = str(freeze.get("freeze_completion_status") or "")
    artifact_validation = str(paper.get("artifact_validation_status") or "")
    exit_code = freeze.get("exit_code")

    if publish_state == "passed":
        if artifact_validation != "passed":
            errors.append("publish passed requires artifact_validation_status=passed")
        if publish_completed is not True:
            errors.append("publish passed requires publish_completed=true")
        if formal_modified is not True:
            errors.append("publish passed requires formal_artifacts_modified=true")
        if post_publish_validation_passed is not True:
            errors.append("publish passed requires post_publish_validation_passed=true")
    if publish_completed is True and publish_state.startswith("passed") and formal_modified is not True:
        errors.append("publish completed passed requires formal_artifacts_modified=true")

    if publish_state in COMMITTED_PUBLISH_STATUSES and present is False:
        errors.append("paper_manifest file required for committed publish")

    if freeze_status == "passed":
        if publish_state != "passed":
            errors.append("freeze passed but publish_status is not passed")
        if lock_released is not True:
            errors.append("freeze passed requires lock_released=true")
        if cleanup_warning is True:
            errors.append("freeze passed requires cleanup_warning=false")
        if lock_warning is True:
            errors.append("freeze passed requires lock_warning=false")
        if exit_code not in {0, "0"}:
            errors.append("freeze passed requires exit_code=0")

    if cleanup_warning is True and freeze_status not in {"failed_cleanup", "failed"}:
        if freeze_completion != "failed_cleanup":
            errors.append("cleanup_warning requires failed_cleanup completion status")
    if lock_warning is True and freeze_status != "failed_lock_cleanup":
        errors.append("lock_warning requires freeze_status=failed_lock_cleanup")
    if publish_state == "rolled_back" and formal_modified is True:
        errors.append("rolled_back publish must not leave formal_artifacts_modified=true")
    if lock_warning is True and lock_released is True:
        errors.append("lock_warning requires lock_released=false")
    if freeze_status == "failed_lock_cleanup" and lock_released is True:
        errors.append("failed_lock_cleanup requires lock_released=false")
    if freeze_status == "failed_cleanup" and cleanup_warning is not True:
        errors.append("failed_cleanup requires cleanup_warning=true")
    if publish_state in ROLLED_BACK_PUBLISH_STATUSES:
        if rollback_completed is not True:
            errors.append("rolled_back requires rollback_completed=true")
        if formal_modified is not False:
            errors.append("rolled_back requires formal_artifacts_modified=false")
    if publish_state in ROLLBACK_UNCERTAIN_PUBLISH_STATUSES:
        if freeze_status != "rollback_failed":
            errors.append("rollback_failed publish requires freeze_status=rollback_failed")
        if freeze_completion != "rollback_failed":
            errors.append("rollback_failed publish requires freeze_completion_status=rollback_failed")
        if exit_code in {0, "0"}:
            errors.append("rollback_failed requires exit_code!=0")
        if formal_modified is not True:
            errors.append("rollback_failed requires formal_artifacts_modified=true or explicit unknown")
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
        "transaction_id": publish_tx or freeze_tx or paper_tx,
        "paper_manifest_present": present,
        "publish_status": publish_state,
    }


def validate_freeze_status_consistency_paths(
    *,
    paper_manifest_path: Path | None,
    freeze_run_status_path: Path | None,
    publish_status_path: Path | None,
) -> dict[str, Any]:
    paper_load = _load_status_json(paper_manifest_path, label="paper_manifest")
    publish_load = _load_status_json(publish_status_path, label="publish_status")
    freeze_load = _load_status_json(freeze_run_status_path, label="freeze_run_status")

    file_load_status = {
        "paper_manifest": paper_load.to_dict(),
        "publish_status": publish_load.to_dict(),
        "freeze_run_status": freeze_load.to_dict(),
    }
    file_load_status["paper_manifest"]["paper_manifest_present"] = paper_load.is_object

    errors: list[str] = []
    if not publish_load.is_object:
        errors.append(publish_load.error or "publish_status invalid")
    if not freeze_load.is_object:
        errors.append(freeze_load.error or "freeze_run_status invalid")

    if errors:
        return {
            "freeze_status_consistency_passed": False,
            "validated_from_disk": True,
            "status": "failed",
            "errors": errors,
            "file_load_status": file_load_status,
            "checked_paths": {
                "paper_manifest": paper_load.path,
                "publish_status": publish_load.path,
                "freeze_run_status": freeze_load.path,
            },
        }

    publish_payload = publish_load.payload or {}
    publish_state = str(publish_payload.get("publish_status") or "")
    publish_completed = publish_payload.get("publish_completed")
    formal_modified = publish_payload.get("formal_artifacts_modified")
    requires_paper = publish_state_requires_current_paper_transaction_id(
        publish_state,
        publish_completed=publish_completed if isinstance(publish_completed, bool) else None,
        formal_artifacts_modified=formal_modified if isinstance(formal_modified, bool) else None,
    )
    if requires_paper and not paper_load.is_object:
        errors.append(paper_load.error or "paper_manifest required for committed publish")

    if errors:
        return {
            "freeze_status_consistency_passed": False,
            "validated_from_disk": True,
            "status": "failed",
            "errors": errors,
            "file_load_status": file_load_status,
            "checked_paths": {
                "paper_manifest": paper_load.path,
                "publish_status": publish_load.path,
                "freeze_run_status": freeze_load.path,
            },
        }

    result = validate_freeze_status_consistency(
        paper_manifest=paper_load.payload or {},
        freeze_run_status=freeze_load.payload or {},
        publish_status=publish_payload,
        paper_manifest_present=paper_load.is_object,
    )
    result["validated_from_disk"] = True
    result["file_load_status"] = file_load_status
    result["checked_paths"] = {
        "paper_manifest": paper_load.path,
        "publish_status": publish_load.path,
        "freeze_run_status": freeze_load.path,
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
