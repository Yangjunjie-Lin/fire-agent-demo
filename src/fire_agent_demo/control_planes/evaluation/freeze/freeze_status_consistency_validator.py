"""Cross-check artifact validation, publish transaction, and freeze completion status."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.freeze.checksum_validator import try_sha256_file

COMMITTED_PUBLISH_STATUSES = {
    "passed",
    "passed_with_cleanup_warning",
    "passed_with_lock_warning",
    "passed_with_post_commit_warning",
}

KNOWN_PUBLISH_STATUSES = {
    "failed_preflight",
    "lock_conflict",
    "preparation_failed",
    "rolled_back",
    "rollback_failed",
    *COMMITTED_PUBLISH_STATUSES,
}

WARNING_PUBLISH_STATUSES = COMMITTED_PUBLISH_STATUSES - {"passed"}

KNOWN_FREEZE_STATUSES = {
    "pending",
    "failed",
    "passed",
    "failed_cleanup",
    "failed_lock_cleanup",
    "failed_post_commit_cleanup",
    "failed_status_consistency",
    "failed_receipt_validation",
    "rollback_failed",
}

KNOWN_FREEZE_COMPLETION_STATUSES = {
    "pending",
    "failed",
    "passed",
    "failed_cleanup",
    "failed_lock_cleanup",
    "failed_post_commit_cleanup",
    "failed_status_consistency",
    "failed_receipt_validation",
    "rollback_failed",
}

EXPECTED_FREEZE_STATE_BY_PUBLISH_STATUS: dict[str, set[str]] = {
    "failed_preflight": {"failed"},
    "lock_conflict": {"failed"},
    "preparation_failed": {"failed"},
    "rolled_back": {"failed"},
    "rollback_failed": {"rollback_failed"},
    "passed": {"passed", "failed_receipt_validation"},
    "passed_with_cleanup_warning": {"failed_cleanup"},
    "passed_with_lock_warning": {"failed_lock_cleanup"},
    "passed_with_post_commit_warning": {"failed_post_commit_cleanup"},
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
    "publish_attempted",
    "publish_completed",
    "formal_artifacts_modified",
    "rollback_attempted",
    "rollback_completed",
    "post_publish_validation_passed",
    "backup_cleanup_attempted",
    "backup_cleanup_completed",
    "backup_paths_removed",
    "cleanup_warning",
    "lock_acquired",
    "lock_released",
    "lock_warning",
)

MIRRORED_OPTIONAL_FIELDS = (
    "lock_release_error",
)

MIRRORED_STRING_FIELDS = (
    "transaction_id",
    "publish_status",
)

_MISSING = object()

_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
_GIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")

RECEIPT_SCHEMA_VERSION = "fireagent-freeze-completion-receipt-v1"
RECEIPT_TYPE = "fireagent_freeze_completion_receipt_v1"
RECEIPT_VALIDATION_REPORT_TYPE = "fireagent_freeze_completion_receipt_validation_v1"
RECEIPT_CANONICAL_FILENAME = "freeze_completion_receipt.json"

_RECEIPT_VALIDATION_MATCH_FLAGS = (
    "header_schema_valid",
    "binding_schema_valid",
    "schema_valid",
    "semantic_validation_passed",
    "validation_passed",
    "transaction_id_matches",
    "source_commit_matches",
    "artifact_manifest_sha_matches",
    "publish_status_sha_matches",
    "freeze_run_status_sha_matches",
    "consistency_report_sha_matches",
)


class FreezeReceiptWriteError(RuntimeError):
    """Raised when freeze completion receipt cannot be written safely."""


@dataclass(frozen=True)
class BoundFileReadResult:
    path: str
    exists: bool
    readable: bool
    sha256: str | None
    valid_utf8: bool
    valid_json: bool
    is_object: bool
    payload: dict[str, Any] | None
    error: str | None


def read_bound_file(path: Path) -> BoundFileReadResult:
    """Read a bound file once; derive SHA-256 and JSON from the same bytes."""
    path_str = str(path).replace("\\", "/")
    if not path.is_file():
        return BoundFileReadResult(
            path_str,
            exists=False,
            readable=False,
            sha256=None,
            valid_utf8=False,
            valid_json=False,
            is_object=False,
            payload=None,
            error="file missing",
        )
    try:
        data = path.read_bytes()
    except OSError as exc:
        return BoundFileReadResult(
            path_str,
            exists=True,
            readable=False,
            sha256=None,
            valid_utf8=False,
            valid_json=False,
            is_object=False,
            payload=None,
            error=f"{type(exc).__name__}: {exc}",
        )
    sha256 = hashlib.sha256(data).hexdigest()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return BoundFileReadResult(
            path_str,
            exists=True,
            readable=True,
            sha256=sha256,
            valid_utf8=False,
            valid_json=False,
            is_object=False,
            payload=None,
            error=f"UnicodeDecodeError: {exc}",
        )
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        return BoundFileReadResult(
            path_str,
            exists=True,
            readable=True,
            sha256=sha256,
            valid_utf8=True,
            valid_json=False,
            is_object=False,
            payload=None,
            error=f"invalid JSON: {exc.msg}",
        )
    if not isinstance(parsed, dict):
        return BoundFileReadResult(
            path_str,
            exists=True,
            readable=True,
            sha256=sha256,
            valid_utf8=True,
            valid_json=True,
            is_object=False,
            payload=None,
            error="must be a JSON object",
        )
    return BoundFileReadResult(
        path_str,
        exists=True,
        readable=True,
        sha256=sha256,
        valid_utf8=True,
        valid_json=True,
        is_object=True,
        payload=parsed,
        error=None,
    )


def _relative_to_required(path: Path, root: Path, *, label: str) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise FreezeReceiptWriteError(f"{label} outside allowed root") from exc


def _resolve_receipt_relative_path(
    path_str: str,
    *,
    root: Path,
    label: str,
    allow_legacy_absolute_paths: bool,
) -> tuple[Path | None, str | None]:
    normalized = str(path_str).replace("\\", "/").strip()
    if not normalized:
        return None, f"{label} path missing"
    parts = Path(normalized).parts
    if ".." in parts:
        return None, f"{label} path traversal rejected"
    candidate = Path(normalized)
    if candidate.is_absolute():
        if not allow_legacy_absolute_paths:
            return None, f"{label} absolute path rejected"
        resolved = candidate.resolve()
        try:
            resolved.relative_to(root.resolve())
        except ValueError:
            return None, f"{label} absolute path outside allowed root"
        return resolved, None
    resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError:
        return None, f"{label} path outside allowed root"
    return resolved, None


def _is_valid_sha256_hex(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256_HEX_RE.match(value))


def _receipt_bound_spec(
    receipt: dict[str, Any],
    *,
    bound_key: str,
    path_key: str,
    sha_key: str,
) -> tuple[str | None, str | None]:
    bound = receipt.get("bound_artifacts")
    if isinstance(bound, dict):
        entry = bound.get(bound_key)
        if isinstance(entry, dict):
            path = entry.get("path")
            sha = entry.get("sha256")
            if path is not None or sha is not None:
                return (
                    str(path).replace("\\", "/") if path is not None else None,
                    str(sha).lower() if isinstance(sha, str) else None,
                )
    path = receipt.get(path_key)
    sha = receipt.get(sha_key)
    return (
        str(path).replace("\\", "/") if path is not None else None,
        str(sha).lower() if isinstance(sha, str) else None,
    )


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
            "payload_present": self.payload is not None,
            "error": self.error,
        }


def _paper_transaction_id(paper: dict[str, Any]) -> str | None:
    """Compatibility parser for consistency validation; not for formal receipt identity."""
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


def _required_non_empty_string(
    value: Any,
    *,
    label: str,
    errors: list[str],
) -> str | None:
    if not isinstance(value, str):
        errors.append(f"{label} must be a string")
        return None
    normalized = value.strip()
    if not normalized:
        errors.append(f"{label} must be a non-empty string")
        return None
    return normalized


def _required_sha256_string(
    value: Any,
    *,
    label: str,
    errors: list[str],
) -> str | None:
    if not isinstance(value, str):
        errors.append(f"{label} must be a string")
        return None
    normalized = value.strip()
    if not normalized:
        errors.append(f"{label} must be a non-empty string")
        return None
    if normalized != normalized.lower():
        errors.append(f"{label} must use lowercase hexadecimal")
        return None
    if not _is_valid_sha256_hex(normalized):
        errors.append(f"{label} has invalid sha256 format")
        return None
    return normalized


def _validate_iso8601_timestamp(
    value: str,
    *,
    label: str,
    errors: list[str],
) -> None:
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"{label} must be ISO-8601")


def publish_state_requires_current_paper_transaction_id(
    publish_status: str,
    *,
    publish_completed: bool | None = None,
    formal_artifacts_modified: bool | None = None,
) -> bool:
    _ = publish_completed, formal_artifacts_modified
    return publish_status in COMMITTED_PUBLISH_STATUSES


def _validate_known_status(
    *,
    field_name: str,
    value: str,
    known: set[str],
    errors: list[str],
) -> None:
    if not value:
        errors.append(f"empty {field_name}")
        return
    if value not in known:
        errors.append(f"unknown {field_name}: {value!r}")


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


def _compare_mirrored_optional_field(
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


def _validate_uncommitted_publish_semantics(
    *,
    publish_state: str,
    publish: dict[str, Any],
    publish_completed: bool | None,
    formal_modified: bool | None,
    post_publish_validation_passed: bool | None,
    rollback_attempted: bool | None,
    rollback_completed: bool | None,
    cleanup_warning: bool | None,
    lock_warning: bool | None,
    lock_acquired: bool | None,
    lock_released: bool | None,
    freeze_status: str,
    freeze_completion: str,
    exit_code: Any,
    errors: list[str],
) -> None:
    if publish_state not in UNCOMMITTED_PUBLISH_STATUSES:
        return

    if publish_completed is not False:
        errors.append(f"{publish_state} requires publish_completed=false")
    if formal_modified is not False:
        errors.append(f"{publish_state} requires formal_artifacts_modified=false")
    if post_publish_validation_passed is not False:
        errors.append(f"{publish_state} requires post_publish_validation_passed=false")
    if rollback_attempted is not False:
        errors.append(f"{publish_state} requires rollback_attempted=false")
    if rollback_completed is not False:
        errors.append(f"{publish_state} requires rollback_completed=false")
    if cleanup_warning is True:
        errors.append(f"{publish_state} requires cleanup_warning=false")
    if lock_warning is True:
        errors.append(f"{publish_state} requires lock_warning=false")
    if freeze_status != "failed" or freeze_completion != "failed":
        errors.append(f"{publish_state} requires freeze_status/completion=failed")
    if exit_code in {0, "0", None}:
        errors.append(f"{publish_state} requires exit_code!=0")

    if publish_state == "failed_preflight":
        for counter in ("prepared_count", "swapped_count", "validated_count"):
            if publish.get(counter, 0) != 0:
                errors.append(f"failed_preflight requires {counter}=0")
        if lock_acquired is True:
            errors.append("failed_preflight requires lock_acquired=false")
    elif publish_state == "lock_conflict":
        if lock_acquired is True:
            errors.append("lock_conflict requires lock_acquired=false")
        if lock_released is True:
            errors.append("lock_conflict requires lock_released=false")
    elif publish_state == "preparation_failed":
        if publish.get("swapped_count", 0) != 0:
            errors.append("preparation_failed requires swapped_count=0")


def _validate_rolled_back_publish_semantics(
    *,
    publish_completed: bool | None,
    formal_modified: bool | None,
    post_publish_validation_passed: bool | None,
    rollback_attempted: bool | None,
    rollback_completed: bool | None,
    cleanup_warning: bool | None,
    lock_warning: bool | None,
    lock_acquired: bool | None,
    lock_released: bool | None,
    freeze_status: str,
    freeze_completion: str,
    exit_code: Any,
    errors: list[str],
) -> None:
    if publish_completed is not False:
        errors.append("rolled_back requires publish_completed=false")
    if formal_modified is not False:
        errors.append("rolled_back requires formal_artifacts_modified=false")
    if post_publish_validation_passed is not False:
        errors.append("rolled_back requires post_publish_validation_passed=false")
    if rollback_attempted is not True:
        errors.append("rolled_back requires rollback_attempted=true")
    if rollback_completed is not True:
        errors.append("rolled_back requires rollback_completed=true")
    if cleanup_warning is True:
        errors.append("rolled_back requires cleanup_warning=false")
    if freeze_status != "failed" or freeze_completion != "failed":
        errors.append("rolled_back requires freeze_status/completion=failed")
    if exit_code in {0, "0", None}:
        errors.append("rolled_back requires exit_code!=0")
    if lock_released is False and lock_warning is not True:
        errors.append(
            "rolled_back with lock_released=false requires lock_warning=true"
        )


def _validate_final_state_policy(
    *,
    publish_state: str,
    freeze_status: str,
    freeze_completion: str,
    allow_provisional_pass: bool,
    errors: list[str],
) -> None:
    provisional_allowed = (
        allow_provisional_pass
        and publish_state == "passed"
        and freeze_status == "pending"
        and freeze_completion == "pending"
    )
    if provisional_allowed:
        return

    if publish_state == "not_started":
        errors.append("not_started publish_status not allowed in final validation")
    if publish_state in WARNING_PUBLISH_STATUSES and (
        freeze_status == "pending" or freeze_completion == "pending"
    ):
        errors.append(
            f"{publish_state} must not have pending freeze_status/completion_status"
        )
    if publish_state == "passed" and (
        freeze_status == "pending" or freeze_completion == "pending"
    ):
        errors.append("passed publish requires final freeze_status/completion=passed")
    if publish_state in UNCOMMITTED_PUBLISH_STATUSES | ROLLED_BACK_PUBLISH_STATUSES | ROLLBACK_UNCERTAIN_PUBLISH_STATUSES:
        if freeze_status == "pending" or freeze_completion == "pending":
            errors.append(
                f"{publish_state} must not have pending freeze_status/completion_status"
            )
    if not allow_provisional_pass and (
        freeze_status == "pending" or freeze_completion == "pending"
    ) and publish_state not in {"", "passed"}:
        if publish_state in WARNING_PUBLISH_STATUSES:
            errors.append(
                f"{publish_state} must not have pending freeze_status/completion_status"
            )


def _validate_committed_publish_semantics(
    *,
    publish_state: str,
    publish: dict[str, Any],
    publish_completed: bool | None,
    formal_modified: bool | None,
    post_publish_validation_passed: bool | None,
    rollback_attempted: bool | None,
    rollback_completed: bool | None,
    cleanup_warning: bool | None,
    lock_warning: bool | None,
    lock_released: bool | None,
    lock_acquired: bool | None,
    backup_cleanup_attempted: bool | None,
    backup_cleanup_completed: bool | None,
    backup_paths_removed: bool | None,
    lock_release_error: Any,
    artifact_validation: str,
    freeze_status: str,
    freeze_completion: str,
    exit_code: Any,
    allow_provisional_pass: bool,
    errors: list[str],
) -> None:
    if publish_state not in COMMITTED_PUBLISH_STATUSES:
        return

    if artifact_validation != "passed":
        errors.append("committed publish requires artifact_validation_status=passed")
    if publish_completed is not True:
        errors.append("committed publish requires publish_completed=true")
    if formal_modified is not True:
        errors.append("committed publish requires formal_artifacts_modified=true")
    if post_publish_validation_passed is not True:
        errors.append("committed publish requires post_publish_validation_passed=true")
    if rollback_attempted is not False:
        errors.append("committed publish requires rollback_attempted=false")
    if rollback_completed is not False:
        errors.append("committed publish requires rollback_completed=false")

    if publish_state == "passed":
        if freeze_status == "failed_receipt_validation":
            if freeze_completion != "failed_receipt_validation":
                errors.append(
                    "failed_receipt_validation requires matching freeze_completion_status"
                )
            if exit_code in {0, "0"}:
                errors.append("failed_receipt_validation requires exit_code!=0")
            errors.append("failed_receipt_validation indicates freeze evidence closure failed")
            return
        if cleanup_warning is True:
            errors.append("passed publish must not have cleanup_warning=true")
        if lock_warning is True:
            errors.append("passed publish must not have lock_warning=true")
        if lock_released is not True:
            errors.append("passed publish requires lock_released=true")
        if allow_provisional_pass and freeze_status == "pending" and freeze_completion == "pending":
            return
        if freeze_status != "passed" or freeze_completion != "passed":
            errors.append("passed publish requires freeze_status/completion=passed")
        if exit_code not in {0, "0"}:
            errors.append("passed publish requires exit_code=0")
    elif publish_state == "passed_with_cleanup_warning":
        if cleanup_warning is not True:
            errors.append("passed_with_cleanup_warning requires cleanup_warning=true")
        if lock_warning is True:
            errors.append("passed_with_cleanup_warning requires lock_warning=false")
        if lock_released is not True:
            errors.append("passed_with_cleanup_warning requires lock_released=true")
        if lock_acquired is not True:
            errors.append("passed_with_cleanup_warning requires lock_acquired=true")
        if backup_cleanup_attempted is not True:
            errors.append("passed_with_cleanup_warning requires backup_cleanup_attempted=true")
        if backup_cleanup_completed is not False:
            errors.append("passed_with_cleanup_warning requires backup_cleanup_completed=false")
        if backup_paths_removed is not False:
            errors.append("passed_with_cleanup_warning requires backup_paths_removed=false")
        if lock_release_error not in {None, ""}:
            errors.append("passed_with_cleanup_warning requires empty lock_release_error")
        if freeze_status != "failed_cleanup" or freeze_completion != "failed_cleanup":
            errors.append(
                "passed_with_cleanup_warning requires freeze_status/completion=failed_cleanup"
            )
        if exit_code in {0, "0"}:
            errors.append("passed_with_cleanup_warning requires exit_code!=0")
    elif publish_state == "passed_with_lock_warning":
        if cleanup_warning is True:
            errors.append("passed_with_lock_warning requires cleanup_warning=false")
        if lock_warning is not True:
            errors.append("passed_with_lock_warning requires lock_warning=true")
        if lock_released is True:
            errors.append("passed_with_lock_warning requires lock_released=false")
        if lock_acquired is not True:
            errors.append("passed_with_lock_warning requires lock_acquired=true")
        if not isinstance(lock_release_error, str) or not lock_release_error.strip():
            errors.append("passed_with_lock_warning requires non-empty lock_release_error")
        if (
            freeze_status != "failed_lock_cleanup"
            or freeze_completion != "failed_lock_cleanup"
        ):
            errors.append(
                "passed_with_lock_warning requires "
                "freeze_status/completion=failed_lock_cleanup"
            )
        if exit_code in {0, "0"}:
            errors.append("passed_with_lock_warning requires exit_code!=0")
    elif publish_state == "passed_with_post_commit_warning":
        if cleanup_warning is not True:
            errors.append("passed_with_post_commit_warning requires cleanup_warning=true")
        if lock_warning is not True:
            errors.append("passed_with_post_commit_warning requires lock_warning=true")
        if lock_released is True:
            errors.append("passed_with_post_commit_warning requires lock_released=false")
        if lock_acquired is not True:
            errors.append("passed_with_post_commit_warning requires lock_acquired=true")
        if not isinstance(lock_release_error, str) or not lock_release_error.strip():
            errors.append("passed_with_post_commit_warning requires non-empty lock_release_error")
        if (
            freeze_status != "failed_post_commit_cleanup"
            or freeze_completion != "failed_post_commit_cleanup"
        ):
            errors.append(
                "passed_with_post_commit_warning requires "
                "freeze_status/completion=failed_post_commit_cleanup"
            )
        if exit_code in {0, "0"}:
            errors.append("passed_with_post_commit_warning requires exit_code!=0")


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
        raw_bytes = path.read_bytes()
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
    try:
        raw = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        return StatusFileLoadResult(
            path=path_str,
            exists=True,
            readable=True,
            valid_json=False,
            is_object=False,
            payload=None,
            error=f"{label} invalid UTF-8: {exc}",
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
    allow_provisional_pass: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    paper = paper_manifest or {}
    freeze = freeze_run_status or {}
    publish = publish_status or {}
    present = paper_manifest_present if paper_manifest_present is not None else bool(paper)

    if not publish:
        errors.append("publish_status payload missing")
    if not freeze:
        errors.append("freeze_run_status payload missing")

    publish_state = str(publish.get("publish_status") or "")
    freeze_status = str(freeze.get("freeze_status") or "")
    freeze_completion = str(freeze.get("freeze_completion_status") or "")

    _validate_known_status(
        field_name="publish_status",
        value=publish_state,
        known=KNOWN_PUBLISH_STATUSES,
        errors=errors,
    )
    _validate_known_status(
        field_name="freeze_status",
        value=freeze_status,
        known=KNOWN_FREEZE_STATUSES,
        errors=errors,
    )
    _validate_known_status(
        field_name="freeze_completion_status",
        value=freeze_completion,
        known=KNOWN_FREEZE_COMPLETION_STATUSES,
        errors=errors,
    )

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

    for field in MIRRORED_OPTIONAL_FIELDS:
        _compare_mirrored_optional_field(
            errors,
            field=field,
            authoritative=publish,
            mirror=freeze,
            required=bool(publish and freeze),
        )

    publish_completed = _strict_bool(
        publish, "publish_completed", errors=errors, source_name="publish_status.json"
    )
    formal_modified = _strict_bool(
        publish,
        "formal_artifacts_modified",
        errors=errors,
        source_name="publish_status.json",
    )
    rollback_attempted = _strict_bool(
        publish, "rollback_attempted", errors=errors, source_name="publish_status.json"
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
    publish_attempted = _strict_bool(
        publish, "publish_attempted", errors=errors, source_name="publish_status.json"
    )
    lock_acquired = _strict_bool(
        publish, "lock_acquired", errors=errors, source_name="publish_status.json"
    )
    backup_cleanup_attempted = _strict_bool(
        publish,
        "backup_cleanup_attempted",
        errors=errors,
        source_name="publish_status.json",
    )
    backup_cleanup_completed = _strict_bool(
        publish,
        "backup_cleanup_completed",
        errors=errors,
        source_name="publish_status.json",
    )
    backup_paths_removed = _strict_bool(
        publish,
        "backup_paths_removed",
        errors=errors,
        source_name="publish_status.json",
    )
    lock_release_error = publish.get("lock_release_error")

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

    requires_paper_tx = publish_state_requires_current_paper_transaction_id(publish_state)
    if requires_paper_tx:
        if not present:
            errors.append("paper_manifest required for committed publish")
        if not paper_tx:
            errors.append("paper transaction_id missing for committed publish")
        elif publish_tx and paper_tx != publish_tx:
            errors.append(
                f"paper transaction_id mismatch: paper={paper_tx!r} publish={publish_tx!r}"
            )
        elif freeze_tx and paper_tx != freeze_tx:
            errors.append(
                f"paper transaction_id mismatch: paper={paper_tx!r} freeze={freeze_tx!r}"
            )

    artifact_validation = str(paper.get("artifact_validation_status") or "")
    exit_code = freeze.get("exit_code")

    if publish_state in EXPECTED_FREEZE_STATE_BY_PUBLISH_STATUS:
        provisional_passed = (
            allow_provisional_pass
            and publish_state == "passed"
            and freeze_status == "pending"
            and freeze_completion == "pending"
        )
        if not provisional_passed:
            allowed = EXPECTED_FREEZE_STATE_BY_PUBLISH_STATUS[publish_state]
            if freeze_status not in allowed:
                errors.append(
                    f"freeze_status {freeze_status!r} not allowed for publish_status "
                    f"{publish_state!r}; expected one of {sorted(allowed)}"
                )
            if freeze_completion not in allowed:
                errors.append(
                    f"freeze_completion_status {freeze_completion!r} not allowed for "
                    f"publish_status {publish_state!r}; expected one of {sorted(allowed)}"
                )
    elif freeze_completion and freeze_status and freeze_completion != freeze_status:
        allowed_pairs = {
            ("pending", "pending"),
            ("failed", "failed"),
            ("passed", "passed"),
            ("failed_cleanup", "failed_cleanup"),
            ("failed_lock_cleanup", "failed_lock_cleanup"),
            ("failed_post_commit_cleanup", "failed_post_commit_cleanup"),
            ("failed_status_consistency", "failed_status_consistency"),
            ("rollback_failed", "rollback_failed"),
        }
        if (freeze_status, freeze_completion) not in allowed_pairs:
            errors.append(
                f"freeze_completion_status {freeze_completion!r} inconsistent with "
                f"freeze_status {freeze_status!r}"
            )

    if publish_state in COMMITTED_PUBLISH_STATUSES and present is False:
        errors.append("paper_manifest file required for committed publish")

    _validate_final_state_policy(
        publish_state=publish_state,
        freeze_status=freeze_status,
        freeze_completion=freeze_completion,
        allow_provisional_pass=allow_provisional_pass,
        errors=errors,
    )

    if publish_state in UNCOMMITTED_PUBLISH_STATUSES:
        _validate_uncommitted_publish_semantics(
            publish_state=publish_state,
            publish=publish,
            publish_completed=publish_completed,
            formal_modified=formal_modified,
            post_publish_validation_passed=post_publish_validation_passed,
            rollback_attempted=rollback_attempted,
            rollback_completed=rollback_completed,
            cleanup_warning=cleanup_warning,
            lock_warning=lock_warning,
            lock_acquired=lock_acquired,
            lock_released=lock_released,
            freeze_status=freeze_status,
            freeze_completion=freeze_completion,
            exit_code=exit_code,
            errors=errors,
        )

    if publish_state in ROLLED_BACK_PUBLISH_STATUSES:
        _validate_rolled_back_publish_semantics(
            publish_completed=publish_completed,
            formal_modified=formal_modified,
            post_publish_validation_passed=post_publish_validation_passed,
            rollback_attempted=rollback_attempted,
            rollback_completed=rollback_completed,
            cleanup_warning=cleanup_warning,
            lock_warning=lock_warning,
            lock_acquired=lock_acquired,
            lock_released=lock_released,
            freeze_status=freeze_status,
            freeze_completion=freeze_completion,
            exit_code=exit_code,
            errors=errors,
        )

    if publish_state in ROLLBACK_UNCERTAIN_PUBLISH_STATUSES:
        if rollback_attempted is not True:
            errors.append("rollback_failed requires rollback_attempted=true")
        if rollback_completed is not False:
            errors.append("rollback_failed requires rollback_completed=false")
        if exit_code in {0, "0"}:
            errors.append("rollback_failed requires exit_code!=0")
        if formal_modified is not True:
            errors.append("rollback_failed requires formal_artifacts_modified=true")

    if freeze_status == "failed_status_consistency":
        if freeze_completion != "failed_status_consistency":
            errors.append(
                "failed_status_consistency requires matching freeze_completion_status"
            )

    if present and not paper and publish_state in UNCOMMITTED_PUBLISH_STATUSES | ROLLED_BACK_PUBLISH_STATUSES:
        warnings.append("paper_manifest_absent")

    _validate_committed_publish_semantics(
        publish_state=publish_state,
        publish=publish,
        publish_completed=publish_completed,
        formal_modified=formal_modified,
        post_publish_validation_passed=post_publish_validation_passed,
        rollback_attempted=rollback_attempted,
        rollback_completed=rollback_completed,
        cleanup_warning=cleanup_warning,
        lock_warning=lock_warning,
        lock_released=lock_released,
        lock_acquired=lock_acquired,
        backup_cleanup_attempted=backup_cleanup_attempted,
        backup_cleanup_completed=backup_cleanup_completed,
        backup_paths_removed=backup_paths_removed,
        lock_release_error=lock_release_error,
        artifact_validation=artifact_validation,
        freeze_status=freeze_status,
        freeze_completion=freeze_completion,
        exit_code=exit_code,
        allow_provisional_pass=allow_provisional_pass,
        errors=errors,
    )

    return {
        "freeze_status_consistency_passed": not errors,
        "status": "passed" if not errors else "failed",
        "errors": errors,
        "warnings": warnings,
        "transaction_id": publish_tx or freeze_tx or paper_tx,
        "paper_manifest_present": present,
        "paper_manifest_valid": bool(paper),
        "publish_status": publish_state,
    }


def validate_freeze_status_consistency_paths(
    *,
    paper_manifest_path: Path | None,
    freeze_run_status_path: Path | None,
    publish_status_path: Path | None,
    allow_provisional_pass: bool = False,
) -> dict[str, Any]:
    paper_load = _load_status_json(paper_manifest_path, label="paper_manifest")
    publish_load = _load_status_json(publish_status_path, label="publish_status")
    freeze_load = _load_status_json(freeze_run_status_path, label="freeze_run_status")

    file_load_status = {
        "paper_manifest": paper_load.to_dict(),
        "publish_status": publish_load.to_dict(),
        "freeze_run_status": freeze_load.to_dict(),
    }

    errors: list[str] = []
    warnings: list[str] = []

    if paper_load.exists and not paper_load.is_object:
        errors.append(
            "existing paper_manifest invalid after uncommitted/rollback state: "
            f"{paper_load.error}"
        )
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
            "warnings": warnings,
            "paper_manifest_present": paper_load.exists,
            "paper_manifest_valid": paper_load.is_object,
            "paper_manifest_error": paper_load.error,
            "file_load_status": file_load_status,
            "checked_paths": {
                "paper_manifest": paper_load.path,
                "publish_status": publish_load.path,
                "freeze_run_status": freeze_load.path,
            },
        }

    publish_payload = publish_load.payload or {}
    publish_state = str(publish_payload.get("publish_status") or "")
    requires_paper = publish_state_requires_current_paper_transaction_id(publish_state)
    if requires_paper and not paper_load.is_object:
        errors.append(paper_load.error or "paper_manifest required for committed publish")

    if (
        publish_state in UNCOMMITTED_PUBLISH_STATUSES | ROLLED_BACK_PUBLISH_STATUSES
        and not paper_load.exists
    ):
        warnings.append("paper_manifest_absent")

    if errors:
        return {
            "freeze_status_consistency_passed": False,
            "validated_from_disk": True,
            "status": "failed",
            "errors": errors,
            "warnings": warnings,
            "paper_manifest_present": paper_load.exists,
            "paper_manifest_valid": paper_load.is_object,
            "paper_manifest_error": paper_load.error,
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
        allow_provisional_pass=allow_provisional_pass,
    )
    result["validated_from_disk"] = True
    result["file_load_status"] = file_load_status
    result["paper_manifest_present"] = paper_load.exists
    result["paper_manifest_valid"] = paper_load.is_object
    result["paper_manifest_error"] = paper_load.error
    result["warnings"] = list(result.get("warnings", [])) + warnings
    result["checked_paths"] = {
        "paper_manifest": paper_load.path,
        "publish_status": publish_load.path,
        "freeze_run_status": freeze_load.path,
    }
    return result


def write_freeze_completion_receipt_validation_report(
    path: Path,
    validation: dict[str, Any],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_receipt_validation_report_payload(
    validation: dict[str, Any],
    *,
    receipt_path: Path,
    run_root: Path,
    receipt_snapshot: BoundFileReadResult | None = None,
) -> dict[str, Any]:
    """Attach receipt binding metadata to a validation report payload."""
    receipt_read = receipt_snapshot if receipt_snapshot is not None else read_bound_file(receipt_path)
    receipt_rel = RECEIPT_CANONICAL_FILENAME
    try:
        receipt_rel = _relative_to_required(receipt_path, run_root, label="receipt")
    except FreezeReceiptWriteError:
        receipt_rel = receipt_path.name.replace("\\", "/")

    receipt_payload = receipt_read.payload or {}
    transaction_id = _non_empty_tx(receipt_payload.get("transaction_id"))
    publish_transaction_id = _non_empty_tx(receipt_payload.get("publish_transaction_id"))
    source_commit_sha = _non_empty_tx(receipt_payload.get("source_commit_sha"))

    errors = validation.get("errors")
    if errors is None:
        errors = []
    elif not isinstance(errors, list):
        errors = [str(errors)]

    return {
        **validation,
        "validation_report_type": RECEIPT_VALIDATION_REPORT_TYPE,
        "receipt_path": receipt_rel,
        "receipt_sha256": receipt_read.sha256,
        "receipt_snapshot_present": receipt_read.exists,
        "receipt_snapshot_readable": receipt_read.readable,
        "transaction_id": transaction_id,
        "publish_transaction_id": publish_transaction_id,
        "source_commit_sha": source_commit_sha,
        "validated_at": datetime.now(timezone.utc).isoformat(),
        "errors": errors,
    }


def build_final_receipt_validation_report_payload(
    *,
    base_report: dict[str, Any],
    receipt_validation: dict[str, Any],
    final_receipt_revalidation: dict[str, Any],
    execution_class: str,
    source_tree_clean_at_start: bool,
    behind_main: int | None,
    initial_evidence_bundle_valid: bool,
    final_receipt_sha_bindings_passed: bool,
) -> dict[str, Any]:
    """Build the final evidence-closure validation report candidate for disk persistence."""
    final_receipt_revalidation_passed = final_receipt_revalidation.get("validation_passed") is True
    receipt_evidence_candidate_complete = (
        initial_evidence_bundle_valid
        and final_receipt_revalidation_passed
        and final_receipt_sha_bindings_passed
    )
    final_report_base = {
        key: value
        for key, value in base_report.items()
        if key
        not in {
            "receipt_evidence_complete",
            "formal_receipt_evidence_complete",
            "formal_eligible",
            "final_bundle_revalidation_passed",
        }
    }

    return {
        **final_report_base,
        "evidence_closure_phase": "final_candidate",
        "validation_passed": True,
        "errors": [],
        "header_schema_valid": receipt_validation.get("header_schema_valid"),
        "binding_schema_valid": receipt_validation.get("binding_schema_valid"),
        "schema_valid": receipt_validation.get("schema_valid"),
        "semantic_validation_passed": receipt_validation.get("semantic_validation_passed"),
        "artifact_manifest_sha_matches": final_receipt_revalidation.get("artifact_manifest_sha_matches"),
        "publish_status_sha_matches": final_receipt_revalidation.get("publish_status_sha_matches"),
        "freeze_run_status_sha_matches": final_receipt_revalidation.get("freeze_run_status_sha_matches"),
        "consistency_report_sha_matches": final_receipt_revalidation.get("consistency_report_sha_matches"),
        "execution_class": execution_class,
        "source_tree_clean_at_start": source_tree_clean_at_start,
        "behind_main": behind_main,
        "initial_evidence_bundle_valid": initial_evidence_bundle_valid,
        "final_receipt_revalidation_passed": final_receipt_revalidation_passed,
        "final_receipt_sha_bindings_passed": final_receipt_sha_bindings_passed,
        "final_bundle_revalidation_required": True,
        "receipt_evidence_candidate_complete": receipt_evidence_candidate_complete,
    }


def _validate_validation_report_errors(
    report: dict[str, Any],
    *,
    errors: list[str],
) -> bool:
    validation_passed_raw = report.get("validation_passed")
    if not isinstance(validation_passed_raw, bool):
        errors.append("validation report validation_passed must be a bool")
    validation_passed = validation_passed_raw is True
    report_errors = report.get("errors")
    if "errors" not in report:
        errors.append("validation report missing errors")
        return False
    if not isinstance(report_errors, list):
        errors.append("validation report errors must be a list")
        return False
    for idx, item in enumerate(report_errors):
        if not isinstance(item, str) or not item.strip():
            errors.append(f"validation report errors[{idx}] must be a non-empty string")
    if validation_passed and report_errors != []:
        errors.append("successful receipt validation report must have errors=[]")
    if report.get("validation_passed") is False and not report_errors:
        errors.append("failed receipt validation report must include errors")
    return True


def _validate_validation_report_execution_context(
    report: dict[str, Any],
    *,
    errors: list[str],
    allow_legacy_report: bool = False,
) -> None:
    if "execution_class" not in report:
        if not allow_legacy_report:
            errors.append("validation report missing execution_class")
    else:
        execution_class = report.get("execution_class")
        if execution_class not in {"engineering", "formal"}:
            errors.append("validation report execution_class must be engineering or formal")

    if "source_tree_clean_at_start" not in report:
        if not allow_legacy_report:
            errors.append("validation report missing source_tree_clean_at_start")
    else:
        clean_start = report.get("source_tree_clean_at_start")
        if not isinstance(clean_start, bool):
            errors.append("validation report source_tree_clean_at_start must be a bool")

    if "behind_main" not in report:
        if not allow_legacy_report:
            errors.append("validation report missing behind_main")
    else:
        behind_main = report.get("behind_main")
        if behind_main is not None:
            if not isinstance(behind_main, int) or isinstance(behind_main, bool) or behind_main < 0:
                errors.append("validation report behind_main must be a non-negative integer or null")

    for field in (
        "receipt_evidence_complete",
        "formal_receipt_evidence_complete",
        "formal_eligible",
    ):
        if field in report and not isinstance(report.get(field), bool):
            errors.append(f"validation report {field} must be a bool")

    phase = report.get("evidence_closure_phase")
    allowed_phases = {"initial", "final_candidate"}
    if allow_legacy_report:
        allowed_phases.add("final")
    if phase is not None and phase not in allowed_phases:
        errors.append("validation report evidence_closure_phase must be initial or final_candidate")

    if phase == "final" and not allow_legacy_report:
        errors.append("legacy validation report evidence_closure_phase=final is not allowed")

    if report.get("validation_passed") is False:
        for field in (
            "receipt_evidence_complete",
            "formal_receipt_evidence_complete",
            "formal_eligible",
        ):
            if report.get(field) is not False:
                errors.append(f"failed validation report {field} must be false")

    if phase == "final_candidate" and report.get("validation_passed") is True:
        for flag in (
            "initial_evidence_bundle_valid",
            "final_receipt_revalidation_passed",
            "final_receipt_sha_bindings_passed",
            "final_bundle_revalidation_required",
            "receipt_evidence_candidate_complete",
        ):
            if report.get(flag) is not True:
                errors.append(f"validation report missing or false {flag}")
        if report.get("final_bundle_revalidation_passed") is True:
            errors.append("validation report must not self-certify final bundle validation")
        if report.get("formal_eligible") is True:
            errors.append("validation report must not self-certify formal eligibility")
        if report.get("formal_receipt_evidence_complete") is True:
            errors.append("validation report must not self-certify formal receipt evidence")


def try_write_freeze_completion_receipt_validation_report(
    path: Path,
    validation: dict[str, Any],
) -> tuple[bool, str | None]:
    try:
        write_freeze_completion_receipt_validation_report(path, validation)
    except OSError as exc:
        return False, (
            "receipt validation report write failed: "
            f"{type(exc).__name__}: {exc}"
        )
    return True, None


def _validate_validation_report_schema(
    report: dict[str, Any],
    *,
    receipt_path: Path,
    run_root: Path,
    receipt_bytes_sha256: str | None,
    allow_legacy_report: bool = False,
) -> tuple[bool, list[str]]:
    errors: list[str] = []
    report_type = report.get("validation_report_type")
    if report_type != RECEIPT_VALIDATION_REPORT_TYPE:
        errors.append(
            f"validation_report_type must be {RECEIPT_VALIDATION_REPORT_TYPE!r}, "
            f"got {report_type!r}"
        )

    validated_at = _required_non_empty_string(
        report.get("validated_at"),
        label="validation report validated_at",
        errors=errors,
    )
    if validated_at:
        _validate_iso8601_timestamp(
            validated_at,
            label="validation report validated_at",
            errors=errors,
        )

    validation_passed = report.get("validation_passed") is True
    receipt_path_str = _required_non_empty_string(
        report.get("receipt_path"),
        label="validation report receipt_path",
        errors=errors,
    )
    if receipt_path_str:
        if receipt_path_str != RECEIPT_CANONICAL_FILENAME:
            errors.append(
                f"validation report receipt_path must be {RECEIPT_CANONICAL_FILENAME!r}"
            )
        resolved, resolve_error = _resolve_receipt_relative_path(
            receipt_path_str,
            root=run_root,
            label="receipt",
            allow_legacy_absolute_paths=False,
        )
        if resolve_error:
            errors.append(resolve_error)
        elif resolved is not None and resolved.resolve() != receipt_path.resolve():
            errors.append("validation report receipt_path does not match canonical receipt file")

    report_sha = report.get("receipt_sha256")
    if validation_passed:
        report_sha_norm = _required_sha256_string(
            report_sha,
            label="validation report receipt_sha256",
            errors=errors,
        )
        if report_sha_norm and receipt_bytes_sha256 and report_sha_norm != receipt_bytes_sha256:
            errors.append("receipt validation report sha binding mismatch")
        tx = _required_non_empty_string(
            report.get("transaction_id"),
            label="validation report transaction_id",
            errors=errors,
        )
        publish_tx = _required_non_empty_string(
            report.get("publish_transaction_id"),
            label="validation report publish_transaction_id",
            errors=errors,
        )
        if tx and publish_tx and tx != publish_tx:
            errors.append("validation report transaction_id fields disagree")
        source_commit = _required_non_empty_string(
            report.get("source_commit_sha"),
            label="validation report source_commit_sha",
            errors=errors,
        )
        if source_commit and not _GIT_SHA_RE.match(source_commit):
            errors.append("validation report source_commit_sha has invalid git sha format")
        for flag in _RECEIPT_VALIDATION_MATCH_FLAGS:
            if flag not in report:
                errors.append(f"validation report missing {flag}")
    elif report_sha is not None and report_sha != "":
        if not isinstance(report_sha, str):
            errors.append("validation report receipt_sha256 must be a string")
        elif not _is_valid_sha256_hex(report_sha.strip().lower()):
            errors.append("validation report receipt_sha256 has invalid sha256 format")

    _validate_validation_report_errors(report, errors=errors)
    _validate_validation_report_execution_context(
        report,
        errors=errors,
        allow_legacy_report=allow_legacy_report,
    )

    return not errors, errors


def validate_freeze_receipt_evidence_bundle(
    *,
    receipt_path: Path,
    receipt_validation_path: Path,
    repo_root: Path,
    run_root: Path,
    expected_artifact_manifest_path: Path,
    expected_publish_status_path: Path | None = None,
    expected_freeze_run_status_path: Path | None = None,
    expected_consistency_report_path: Path | None = None,
    expected_transaction_id: str | None = None,
    expected_source_commit_sha: str | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    result: dict[str, Any] = {
        "evidence_bundle_valid": False,
        "receipt_evidence_complete": False,
        "formal_receipt_evidence_complete": False,
        "formal_eligible": False,
        "receipt_validation_passed": False,
        "validation_report_present": False,
        "validation_report_valid_json": False,
        "validation_report_schema_valid": False,
        "receipt_sha_matches": False,
        "transaction_id_matches": False,
        "source_commit_matches": False,
        "revalidation_matches_report": False,
        "errors": errors,
    }

    revalidation = validate_freeze_completion_receipt(
        receipt_path=receipt_path,
        repo_root=repo_root,
        run_root=run_root,
        expected_artifact_manifest_path=expected_artifact_manifest_path,
        expected_publish_status_path=expected_publish_status_path,
        expected_freeze_run_status_path=expected_freeze_run_status_path,
        expected_consistency_report_path=expected_consistency_report_path,
        expected_transaction_id=expected_transaction_id,
        expected_source_commit_sha=expected_source_commit_sha,
    )
    result["receipt_validation_passed"] = revalidation.get("validation_passed") is True

    receipt_read = read_bound_file(receipt_path)
    if not receipt_validation_path.is_file():
        errors.append("receipt validation report missing")
        result["errors"] = errors
        return result
    result["validation_report_present"] = True

    report_read = read_bound_file(receipt_validation_path)
    if report_read.error:
        errors.append(f"receipt validation report unreadable: {report_read.error}")
        result["errors"] = errors
        return result
    if not report_read.is_object or report_read.payload is None:
        errors.append("receipt validation report must be a JSON object")
        result["errors"] = errors
        return result
    result["validation_report_valid_json"] = True
    report = report_read.payload

    schema_ok, schema_errors = _validate_validation_report_schema(
        report,
        receipt_path=receipt_path,
        run_root=run_root,
        receipt_bytes_sha256=receipt_read.sha256,
    )
    result["validation_report_schema_valid"] = schema_ok
    errors.extend(schema_errors)

    report_sha = report.get("receipt_sha256")
    if isinstance(report_sha, str) and report_sha.strip():
        result["receipt_sha_matches"] = (
            receipt_read.sha256 is not None
            and report_sha.strip().lower() == receipt_read.sha256.lower()
        )
        if not result["receipt_sha_matches"]:
            errors.append("receipt validation report sha binding mismatch")
    elif report.get("validation_passed") is True:
        errors.append("receipt validation report sha binding mismatch")

    receipt_tx = _non_empty_tx((receipt_read.payload or {}).get("publish_transaction_id"))
    if receipt_tx is None:
        receipt_tx = _non_empty_tx((receipt_read.payload or {}).get("transaction_id"))
    report_tx = _non_empty_tx(report.get("transaction_id"))
    if report.get("validation_passed") is True:
        if receipt_tx and report_tx and receipt_tx == report_tx:
            result["transaction_id_matches"] = True
        else:
            errors.append("receipt validation report transaction mismatch")
        receipt_source = _non_empty_tx((receipt_read.payload or {}).get("source_commit_sha"))
        report_source = _non_empty_tx(report.get("source_commit_sha"))
        if receipt_source and report_source and receipt_source == report_source:
            result["source_commit_matches"] = True
        else:
            errors.append("receipt validation report source commit mismatch")
        if expected_transaction_id and report_tx != expected_transaction_id:
            errors.append("receipt validation report transaction mismatch")
        if expected_source_commit_sha and report_source != expected_source_commit_sha:
            errors.append("receipt validation report source commit mismatch")

    report_passed = report.get("validation_passed") is True
    revalidation_passed = revalidation.get("validation_passed") is True
    report_errors = report.get("errors")
    success_errors_valid = isinstance(report_errors, list) and report_errors == []
    if not success_errors_valid and report_passed:
        errors.append("successful receipt validation report must have errors=[]")
    if not report_passed:
        errors.append("receipt validation report does not certify a successful receipt")
    if not revalidation_passed:
        errors.append("receipt revalidation failed")
    if report_passed != revalidation_passed:
        errors.append("receipt evidence bundle revalidation mismatch")
    else:
        flags_match = True
        for flag in _RECEIPT_VALIDATION_MATCH_FLAGS:
            if report.get(flag) != revalidation.get(flag):
                flags_match = False
                if report_passed and revalidation_passed:
                    errors.append(f"receipt evidence bundle {flag} mismatch")
        result["revalidation_matches_report"] = flags_match

    result["evidence_bundle_valid"] = (
        not errors
        and report_passed
        and revalidation_passed
        and success_errors_valid
        and result["validation_report_present"]
        and result["validation_report_valid_json"]
        and result["validation_report_schema_valid"]
        and result["receipt_sha_matches"]
        and result["transaction_id_matches"]
        and result["source_commit_matches"]
        and result["revalidation_matches_report"]
    )
    receipt_evidence_complete = (
        result["evidence_bundle_valid"]
        and report.get("evidence_closure_phase") == "final_candidate"
        and report.get("initial_evidence_bundle_valid") is True
        and report.get("final_receipt_revalidation_passed") is True
        and report.get("final_receipt_sha_bindings_passed") is True
    )
    formal_receipt_evidence_complete = (
        receipt_evidence_complete
        and report.get("execution_class") == "formal"
    )
    formal_eligible = (
        formal_receipt_evidence_complete
        and report.get("source_tree_clean_at_start") is True
        and report.get("behind_main") == 0
    )
    result["receipt_evidence_complete"] = receipt_evidence_complete
    result["formal_receipt_evidence_complete"] = formal_receipt_evidence_complete
    result["formal_eligible"] = formal_eligible
    result["errors"] = errors
    return result


def _validate_receipt_header_schema(receipt: dict[str, Any]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    schema_version = receipt.get("schema_version")
    receipt_type = receipt.get("receipt_type")
    if schema_version != RECEIPT_SCHEMA_VERSION:
        errors.append(
            f"receipt schema_version must be {RECEIPT_SCHEMA_VERSION!r}, got {schema_version!r}"
        )
    if receipt_type != RECEIPT_TYPE:
        errors.append(f"receipt_type must be {RECEIPT_TYPE!r}, got {receipt_type!r}")
    if receipt.get("freeze_status_consistency_passed") is not True:
        errors.append("receipt freeze_status_consistency_passed must be true")
    receipt_completion = str(receipt.get("freeze_completion_status") or "")
    if receipt_completion != "passed":
        errors.append(
            f"receipt freeze_completion_status must be passed, got {receipt_completion!r}"
        )
    generated_at = _required_non_empty_string(
        receipt.get("generated_at"),
        label="receipt generated_at",
        errors=errors,
    )
    if generated_at:
        _validate_iso8601_timestamp(
            generated_at,
            label="receipt generated_at",
            errors=errors,
        )
    created_at = _required_non_empty_string(
        receipt.get("created_at"),
        label="receipt created_at",
        errors=errors,
    )
    if created_at and generated_at and created_at != generated_at:
        errors.append("receipt created_at must match generated_at")
    source_commit_sha = _required_non_empty_string(
        receipt.get("source_commit_sha"),
        label="receipt source_commit_sha",
        errors=errors,
    )
    if source_commit_sha and not _GIT_SHA_RE.match(source_commit_sha):
        errors.append("receipt source_commit_sha has invalid git sha format")
    tx = receipt.get("transaction_id")
    publish_tx = receipt.get("publish_transaction_id")
    if not isinstance(tx, str) or not tx.strip():
        errors.append("receipt transaction_id missing")
    if not isinstance(publish_tx, str) or not publish_tx.strip():
        errors.append("receipt publish_transaction_id missing")
    elif isinstance(tx, str) and tx.strip() and tx.strip() != publish_tx.strip():
        errors.append("receipt transaction_id and publish_transaction_id must match")
    return not errors, errors


def _validate_receipt_binding_schema(
    receipt: dict[str, Any],
    *,
    allow_legacy_receipt: bool,
) -> tuple[bool, list[str]]:
    errors: list[str] = []
    bound = receipt.get("bound_artifacts")
    if not isinstance(bound, dict):
        errors.append("receipt bound_artifacts must be an object")
        return False, errors

    bound_specs = (
        ("artifact_manifest", "artifact_manifest_path", "artifact_manifest_sha256"),
        ("publish_status", "publish_status_path", "publish_status_sha256"),
        ("freeze_run_status", "freeze_run_status_path", "freeze_run_status_sha256"),
        ("consistency_report", "freeze_status_consistency_path", "consistency_report_sha256"),
    )
    for bound_key, path_key, sha_key in bound_specs:
        bound_entry = bound.get(bound_key)
        flat_path = receipt.get(path_key)
        flat_sha = receipt.get(sha_key)

        if allow_legacy_receipt:
            flat_path_str = str(flat_path).replace("\\", "/") if flat_path is not None else None
            bound_path_str = (
                str(bound_entry.get("path")).replace("\\", "/")
                if isinstance(bound_entry, dict) and bound_entry.get("path") is not None
                else None
            )
            if flat_path_str and bound_path_str and flat_path_str != bound_path_str:
                errors.append(f"receipt {bound_key} path fields disagree")
            flat_sha_str = str(flat_sha).lower() if isinstance(flat_sha, str) else None
            bound_sha_str = (
                str(bound_entry.get("sha256")).lower()
                if isinstance(bound_entry, dict) and isinstance(bound_entry.get("sha256"), str)
                else None
            )
            if flat_sha_str and bound_sha_str and flat_sha_str != bound_sha_str:
                errors.append(f"receipt {bound_key} sha256 fields disagree")
            sha_value = flat_sha_str or bound_sha_str
            if sha_value and not _is_valid_sha256_hex(sha_value):
                errors.append(f"receipt {bound_key} sha256 has invalid format")
            continue

        if not isinstance(bound_entry, dict):
            errors.append(f"receipt missing bound_artifacts entry for {bound_key}")
            continue

        if flat_path is None:
            errors.append(f"receipt missing flat path for {bound_key}")
            flat_path_norm: str | None = None
        else:
            flat_path_norm = _required_non_empty_string(
                flat_path,
                label=f"receipt {bound_key} flat path",
                errors=errors,
            )

        if bound_entry.get("path") is None:
            errors.append(f"receipt missing bound path for {bound_key}")
            bound_path_norm: str | None = None
        else:
            bound_path_norm = _required_non_empty_string(
                bound_entry.get("path"),
                label=f"receipt {bound_key} bound path",
                errors=errors,
            )

        if flat_sha is None:
            errors.append(f"receipt missing flat sha256 for {bound_key}")
            flat_sha_norm: str | None = None
        else:
            flat_sha_norm = _required_sha256_string(
                flat_sha,
                label=f"receipt {bound_key} flat sha256",
                errors=errors,
            )

        if bound_entry.get("sha256") is None:
            errors.append(f"receipt missing bound sha256 for {bound_key}")
            bound_sha_norm: str | None = None
        else:
            bound_sha_norm = _required_sha256_string(
                bound_entry.get("sha256"),
                label=f"receipt {bound_key} bound sha256",
                errors=errors,
            )

        if flat_path_norm and bound_path_norm:
            flat_path_cmp = flat_path_norm.replace("\\", "/")
            bound_path_cmp = bound_path_norm.replace("\\", "/")
            if flat_path_cmp != bound_path_cmp:
                errors.append(f"receipt {bound_key} path fields disagree")

        if flat_sha_norm and bound_sha_norm and flat_sha_norm != bound_sha_norm:
            errors.append(f"receipt {bound_key} sha256 fields disagree")

    return not errors, errors


def _require_matching_tx(
    *,
    label: str,
    file_tx: str | None,
    receipt_tx: str,
    errors: list[str],
) -> None:
    if not file_tx:
        errors.append(f"receipt {label} transaction_id missing")
    elif file_tx != receipt_tx:
        errors.append(f"receipt {label} transaction_id mismatch")


def _receipt_validation_result_base(*, receipt_present: bool) -> dict[str, Any]:
    return {
        "validation_passed": False,
        "receipt_present": receipt_present,
        "receipt_valid_json": False,
        "header_schema_valid": False,
        "binding_schema_valid": False,
        "schema_valid": False,
        "semantic_validation_passed": False,
        "transaction_id_matches": False,
        "source_commit_matches": False,
        "artifact_manifest_sha_matches": False,
        "publish_status_sha_matches": False,
        "freeze_run_status_sha_matches": False,
        "consistency_report_sha_matches": False,
        "errors": [],
    }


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
    repo_root: Path,
    run_root: Path,
) -> dict[str, Any]:
    if not transaction_id.strip():
        raise FreezeReceiptWriteError("receipt transaction_id missing")
    if not source_commit_sha.strip():
        raise FreezeReceiptWriteError("receipt source_commit_sha missing")

    artifact_rel = _relative_to_required(
        artifact_manifest_path, repo_root, label="artifact_manifest"
    )
    publish_rel = _relative_to_required(
        publish_status_path, run_root, label="publish_status"
    )
    freeze_rel = _relative_to_required(
        freeze_run_status_path, run_root, label="freeze_run_status"
    )
    consistency_rel = _relative_to_required(
        consistency_path, run_root, label="consistency_report"
    )

    bound_reads = {
        "artifact_manifest": read_bound_file(repo_root / artifact_rel),
        "publish_status": read_bound_file(run_root / publish_rel),
        "freeze_run_status": read_bound_file(run_root / freeze_rel),
        "consistency_report": read_bound_file(run_root / consistency_rel),
    }
    bound_shas: dict[str, str] = {}
    for label, read_result in bound_reads.items():
        if read_result.error:
            raise FreezeReceiptWriteError(
                f"{label} unreadable for receipt: {read_result.error}"
            )
        assert read_result.sha256 is not None
        bound_shas[label] = read_result.sha256

    generated_at = datetime.now(timezone.utc).isoformat()
    payload = {
        "schema_version": RECEIPT_SCHEMA_VERSION,
        "receipt_type": RECEIPT_TYPE,
        "transaction_id": transaction_id,
        "publish_transaction_id": transaction_id,
        "artifact_manifest_path": artifact_rel,
        "publish_status_path": publish_rel,
        "freeze_run_status_path": freeze_rel,
        "freeze_status_consistency_path": consistency_rel,
        "artifact_manifest_sha256": bound_shas["artifact_manifest"],
        "publish_status_sha256": bound_shas["publish_status"],
        "freeze_run_status_sha256": bound_shas["freeze_run_status"],
        "consistency_report_sha256": bound_shas["consistency_report"],
        "bound_artifacts": {
            "artifact_manifest": {
                "path": artifact_rel,
                "sha256": bound_shas["artifact_manifest"],
            },
            "publish_status": {"path": publish_rel, "sha256": bound_shas["publish_status"]},
            "freeze_run_status": {
                "path": freeze_rel,
                "sha256": bound_shas["freeze_run_status"],
            },
            "consistency_report": {
                "path": consistency_rel,
                "sha256": bound_shas["consistency_report"],
            },
        },
        "freeze_status_consistency_passed": freeze_status_consistency_passed,
        "freeze_completion_status": freeze_completion_status,
        "source_commit_sha": source_commit_sha,
        "generated_at": generated_at,
        "created_at": generated_at,
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        raise FreezeReceiptWriteError(
            f"freeze completion receipt write failed: {type(exc).__name__}: {exc}"
        ) from exc
    return payload


def validate_freeze_completion_receipt(
    *,
    receipt_path: Path,
    repo_root: Path,
    run_root: Path,
    expected_artifact_manifest_path: Path,
    expected_publish_status_path: Path | None = None,
    expected_freeze_run_status_path: Path | None = None,
    expected_consistency_report_path: Path | None = None,
    expected_transaction_id: str | None = None,
    expected_source_commit_sha: str | None = None,
    allow_legacy_receipt: bool = False,
    allow_legacy_absolute_paths: bool = False,
) -> dict[str, Any]:
    header_errors: list[str] = []
    binding_errors: list[str] = []
    semantic_errors: list[str] = []
    result = _receipt_validation_result_base(receipt_present=receipt_path.is_file())

    if not receipt_path.is_file():
        semantic_errors.append(f"freeze completion receipt missing: {receipt_path}")
        result["errors"] = semantic_errors
        return result

    try:
        receipt_bytes = receipt_path.read_bytes()
    except OSError as exc:
        semantic_errors.append(
            f"freeze completion receipt unreadable: {type(exc).__name__}: {exc}"
        )
        result["errors"] = semantic_errors
        return result

    try:
        raw = receipt_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        semantic_errors.append(f"freeze completion receipt invalid UTF-8: {exc}")
        result["errors"] = semantic_errors
        return result

    try:
        receipt = json.loads(raw)
    except json.JSONDecodeError as exc:
        semantic_errors.append(f"freeze completion receipt invalid JSON: {exc.msg}")
        result["errors"] = semantic_errors
        return result

    if not isinstance(receipt, dict):
        semantic_errors.append("freeze completion receipt must be a JSON object")
        result["errors"] = semantic_errors
        return result

    result["receipt_valid_json"] = True

    header_ok, header_errors = _validate_receipt_header_schema(receipt)
    binding_ok, binding_errors = _validate_receipt_binding_schema(
        receipt,
        allow_legacy_receipt=allow_legacy_receipt,
    )
    result["header_schema_valid"] = header_ok
    result["binding_schema_valid"] = binding_ok
    result["schema_valid"] = header_ok and binding_ok

    tx = receipt.get("transaction_id")
    publish_tx = receipt.get("publish_transaction_id")
    receipt_tx = _non_empty_tx(publish_tx) or _non_empty_tx(tx) or ""
    receipt_source = _non_empty_tx(receipt.get("source_commit_sha")) or ""

    if expected_transaction_id is not None:
        result["transaction_id_matches"] = receipt_tx == expected_transaction_id
        if not result["transaction_id_matches"]:
            semantic_errors.append(
                f"receipt transaction_id mismatch: expected={expected_transaction_id!r} "
                f"receipt={receipt_tx!r}"
            )
    else:
        result["transaction_id_matches"] = bool(receipt_tx)

    if expected_source_commit_sha is not None:
        result["source_commit_matches"] = receipt_source == expected_source_commit_sha
        if not result["source_commit_matches"]:
            semantic_errors.append(
                f"receipt source_commit_sha mismatch: expected={expected_source_commit_sha!r} "
                f"receipt={receipt_source!r}"
            )
    else:
        result["source_commit_matches"] = bool(receipt_source)

    expected_manifest = expected_artifact_manifest_path.resolve()
    expected_publish = (
        expected_publish_status_path or (run_root / "publish_status.json")
    ).resolve()
    expected_freeze = (
        expected_freeze_run_status_path or (run_root / "freeze_run_status.json")
    ).resolve()
    expected_consistency = (
        expected_consistency_report_path
        or (run_root / "freeze_status_consistency_validator.json")
    ).resolve()
    canonical_paths = {
        "artifact_manifest": expected_manifest,
        "publish_status": expected_publish,
        "freeze_run_status": expected_freeze,
        "consistency_report": expected_consistency,
    }

    bound_specs = (
        ("artifact_manifest", "artifact_manifest_path", "artifact_manifest_sha256", repo_root),
        ("publish_status", "publish_status_path", "publish_status_sha256", run_root),
        ("freeze_run_status", "freeze_run_status_path", "freeze_run_status_sha256", run_root),
        (
            "consistency_report",
            "freeze_status_consistency_path",
            "consistency_report_sha256",
            run_root,
        ),
    )
    match_keys = {
        "artifact_manifest": "artifact_manifest_sha_matches",
        "publish_status": "publish_status_sha_matches",
        "freeze_run_status": "freeze_run_status_sha_matches",
        "consistency_report": "consistency_report_sha_matches",
    }
    loaded_payloads: dict[str, dict[str, Any]] = {}

    if not result["schema_valid"]:
        result["semantic_validation_passed"] = False
        result["validation_passed"] = False
        result["errors"] = header_errors + binding_errors + semantic_errors
        return result

    bound = receipt.get("bound_artifacts")
    assert isinstance(bound, dict)

    for bound_key, path_key, sha_key, root in bound_specs:
        bound_entry = bound.get(bound_key)
        assert isinstance(bound_entry, dict)
        flat_path = receipt.get(path_key)
        flat_sha = receipt.get(sha_key)
        flat_path_str = str(flat_path).replace("\\", "/")
        flat_sha_str = str(flat_sha).lower()
        path_str = flat_path_str
        sha_value = flat_sha_str
        match_field = match_keys[bound_key]

        resolved, resolve_error = _resolve_receipt_relative_path(
            path_str,
            root=root,
            label=bound_key,
            allow_legacy_absolute_paths=allow_legacy_absolute_paths,
        )
        if resolve_error:
            semantic_errors.append(resolve_error)
            continue
        assert resolved is not None

        if resolved.resolve() != canonical_paths[bound_key]:
            semantic_errors.append(
                f"receipt {bound_key} path does not match expected canonical file"
            )
            continue

        read_result = read_bound_file(resolved)
        if read_result.error:
            semantic_errors.append(
                f"receipt bound file unreadable ({bound_key}): {read_result.error}"
            )
            continue
        if read_result.sha256 is None or read_result.sha256.lower() != sha_value.lower():
            semantic_errors.append(f"receipt {bound_key} sha256 mismatch")
            continue

        result[match_field] = True
        if read_result.payload is None:
            semantic_errors.append(f"receipt bound file must be object ({bound_key})")
            continue
        loaded_payloads[bound_key] = read_result.payload

    consistency_payload = loaded_payloads.get("consistency_report")
    if consistency_payload is not None:
        if consistency_payload.get("freeze_status_consistency_passed") is not True:
            semantic_errors.append("receipt consistency report validation failed")
        if consistency_payload.get("validated_from_disk") is not True:
            semantic_errors.append("receipt consistency report requires validated_from_disk=true")
        consistency_errors = consistency_payload.get("errors") or []
        if consistency_errors:
            semantic_errors.append("receipt consistency report errors must be empty")
        _require_matching_tx(
            label="consistency report",
            file_tx=_non_empty_tx(consistency_payload.get("transaction_id")),
            receipt_tx=receipt_tx,
            errors=semantic_errors,
        )

    publish_payload = loaded_payloads.get("publish_status")
    if publish_payload is not None:
        publish_state = str(publish_payload.get("publish_status") or "")
        if publish_state != "passed":
            semantic_errors.append(f"receipt publish_status must be passed, got {publish_state!r}")
        if publish_payload.get("publish_completed") is not True:
            semantic_errors.append("receipt publish_status requires publish_completed=true")
        if publish_payload.get("formal_artifacts_modified") is not True:
            semantic_errors.append("receipt publish_status requires formal_artifacts_modified=true")
        if publish_payload.get("post_publish_validation_passed") is not True:
            semantic_errors.append("receipt publish_status requires post_publish_validation_passed=true")
        _require_matching_tx(
            label="publish_status",
            file_tx=_non_empty_tx(publish_payload.get("transaction_id")),
            receipt_tx=receipt_tx,
            errors=semantic_errors,
        )

    freeze_payload = loaded_payloads.get("freeze_run_status")
    if freeze_payload is not None:
        if str(freeze_payload.get("freeze_status") or "") != "passed":
            semantic_errors.append("receipt freeze_run_status requires freeze_status=passed")
        if str(freeze_payload.get("freeze_completion_status") or "") != "passed":
            semantic_errors.append(
                "receipt freeze_run_status requires freeze_completion_status=passed"
            )
        if freeze_payload.get("exit_code") not in {0, "0"}:
            semantic_errors.append("receipt freeze_run_status requires exit_code=0")
        _require_matching_tx(
            label="freeze_run_status",
            file_tx=_non_empty_tx(freeze_payload.get("transaction_id")),
            receipt_tx=receipt_tx,
            errors=semantic_errors,
        )

    manifest_payload = loaded_payloads.get("artifact_manifest")
    if manifest_payload is not None:
        if str(manifest_payload.get("artifact_validation_status") or "") != "passed":
            semantic_errors.append("receipt artifact_manifest requires artifact_validation_status=passed")
        manifest_publish_tx = _non_empty_tx(manifest_payload.get("publish_transaction_id"))
        manifest_plain_tx = _non_empty_tx(manifest_payload.get("transaction_id"))
        if not manifest_publish_tx:
            semantic_errors.append("receipt artifact_manifest publish_transaction_id missing")
        elif manifest_plain_tx and manifest_plain_tx != manifest_publish_tx:
            semantic_errors.append("receipt artifact_manifest transaction_id fields disagree")
        else:
            _require_matching_tx(
                label="artifact_manifest",
                file_tx=manifest_publish_tx,
                receipt_tx=receipt_tx,
                errors=semantic_errors,
            )

    result["semantic_validation_passed"] = not semantic_errors
    result["validation_passed"] = (
        result["schema_valid"] and result["semantic_validation_passed"]
    )
    result["errors"] = header_errors + binding_errors + semantic_errors
    return result
