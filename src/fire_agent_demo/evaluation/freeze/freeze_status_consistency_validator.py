"""Cross-check artifact validation, publish transaction, and freeze completion status."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.evaluation.freeze.checksum_validator import sha256_file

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
    "rollback_failed",
}

EXPECTED_FREEZE_STATE_BY_PUBLISH_STATUS: dict[str, set[str]] = {
    "failed_preflight": {"failed"},
    "lock_conflict": {"failed"},
    "preparation_failed": {"failed"},
    "rolled_back": {"failed"},
    "rollback_failed": {"rollback_failed"},
    "passed": {"passed"},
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


def _sha256_required(path: Path) -> str:
    digest = sha256_file(path)
    if digest is None:
        raise FileNotFoundError(f"missing bound file for receipt: {path}")
    return digest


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
    artifact_manifest_path = artifact_manifest_path.resolve()
    publish_status_path = publish_status_path.resolve()
    freeze_run_status_path = freeze_run_status_path.resolve()
    consistency_path = consistency_path.resolve()

    artifact_sha = _sha256_required(artifact_manifest_path)
    publish_sha = _sha256_required(publish_status_path)
    freeze_sha = _sha256_required(freeze_run_status_path)
    consistency_sha = _sha256_required(consistency_path)

    artifact_path_str = str(artifact_manifest_path).replace("\\", "/")
    publish_path_str = str(publish_status_path).replace("\\", "/")
    freeze_path_str = str(freeze_run_status_path).replace("\\", "/")
    consistency_path_str = str(consistency_path).replace("\\", "/")
    generated_at = datetime.now(timezone.utc).isoformat()

    payload = {
        "schema_version": "fireagent-freeze-completion-receipt-v1",
        "receipt_type": "fireagent_freeze_completion_receipt_v1",
        "transaction_id": transaction_id,
        "publish_transaction_id": transaction_id,
        "artifact_manifest_path": artifact_path_str,
        "publish_status_path": publish_path_str,
        "freeze_run_status_path": freeze_path_str,
        "freeze_status_consistency_path": consistency_path_str,
        "artifact_manifest_sha256": artifact_sha,
        "publish_status_sha256": publish_sha,
        "freeze_run_status_sha256": freeze_sha,
        "consistency_report_sha256": consistency_sha,
        "bound_artifacts": {
            "artifact_manifest": {"path": artifact_path_str, "sha256": artifact_sha},
            "publish_status": {"path": publish_path_str, "sha256": publish_sha},
            "freeze_run_status": {"path": freeze_path_str, "sha256": freeze_sha},
            "consistency_report": {"path": consistency_path_str, "sha256": consistency_sha},
        },
        "freeze_status_consistency_passed": freeze_status_consistency_passed,
        "freeze_completion_status": freeze_completion_status,
        "source_commit_sha": source_commit_sha,
        "generated_at": generated_at,
        "created_at": generated_at,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def validate_freeze_completion_receipt(
    *,
    receipt_path: Path,
    expected_transaction_id: str | None = None,
    expected_source_commit_sha: str | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    result: dict[str, Any] = {
        "validation_passed": False,
        "receipt_present": receipt_path.is_file(),
        "receipt_valid_json": False,
        "transaction_id_matches": False,
        "source_commit_matches": False,
        "artifact_manifest_sha_matches": False,
        "publish_status_sha_matches": False,
        "freeze_run_status_sha_matches": False,
        "consistency_report_sha_matches": False,
        "errors": errors,
    }

    if not receipt_path.is_file():
        errors.append(f"freeze completion receipt missing: {receipt_path}")
        return result

    try:
        raw = receipt_path.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"freeze completion receipt unreadable: {exc}")
        return result

    try:
        receipt = json.loads(raw)
    except json.JSONDecodeError as exc:
        errors.append(f"freeze completion receipt invalid JSON: {exc.msg}")
        return result

    if not isinstance(receipt, dict):
        errors.append("freeze completion receipt must be a JSON object")
        return result

    result["receipt_valid_json"] = True

    receipt_tx = str(
        receipt.get("publish_transaction_id") or receipt.get("transaction_id") or ""
    ).strip()
    receipt_source = str(receipt.get("source_commit_sha") or "").strip()
    receipt_completion = str(receipt.get("freeze_completion_status") or "").strip()

    if expected_transaction_id is not None:
        result["transaction_id_matches"] = receipt_tx == expected_transaction_id
        if not result["transaction_id_matches"]:
            errors.append(
                f"receipt transaction_id mismatch: expected={expected_transaction_id!r} "
                f"receipt={receipt_tx!r}"
            )
    else:
        result["transaction_id_matches"] = bool(receipt_tx)

    if not receipt_tx:
        errors.append("receipt missing publish transaction_id")

    if expected_source_commit_sha is not None:
        result["source_commit_matches"] = receipt_source == expected_source_commit_sha
        if not result["source_commit_matches"]:
            errors.append(
                f"receipt source_commit_sha mismatch: expected={expected_source_commit_sha!r} "
                f"receipt={receipt_source!r}"
            )
    else:
        result["source_commit_matches"] = bool(receipt_source)

    if receipt_completion != "passed":
        errors.append(
            f"receipt freeze_completion_status must be passed, got {receipt_completion!r}"
        )

    bound_specs = (
        ("artifact_manifest", "artifact_manifest_path", "artifact_manifest_sha256"),
        ("publish_status", "publish_status_path", "publish_status_sha256"),
        ("freeze_run_status", "freeze_run_status_path", "freeze_run_status_sha256"),
        ("consistency_report", "freeze_status_consistency_path", "consistency_report_sha256"),
    )
    match_keys = {
        "artifact_manifest": "artifact_manifest_sha_matches",
        "publish_status": "publish_status_sha_matches",
        "freeze_run_status": "freeze_run_status_sha_matches",
        "consistency_report": "consistency_report_sha_matches",
    }
    loaded_payloads: dict[str, dict[str, Any]] = {}

    for bound_key, path_key, sha_key in bound_specs:
        path_str, sha_value = _receipt_bound_spec(
            receipt,
            bound_key=bound_key,
            path_key=path_key,
            sha_key=sha_key,
        )
        flat_sha = receipt.get(sha_key)
        if isinstance(flat_sha, str):
            flat_sha = flat_sha.lower()
            if not _is_valid_sha256_hex(flat_sha):
                errors.append(f"receipt {bound_key} flat sha256 has invalid format")
                continue
            if sha_value and flat_sha != sha_value.lower():
                errors.append(f"receipt {bound_key} sha256 fields disagree")
                continue
            if not sha_value:
                sha_value = flat_sha
        match_field = match_keys[bound_key]
        if not path_str:
            errors.append(f"receipt missing bound path for {bound_key}")
            continue
        if not sha_value:
            errors.append(f"receipt missing bound sha256 for {bound_key}")
            continue
        if not _is_valid_sha256_hex(sha_value):
            errors.append(f"receipt {bound_key} sha256 has invalid format")
            continue

        bound_path = Path(path_str)
        if not bound_path.is_file():
            errors.append(f"receipt bound file missing: {bound_key} ({bound_path})")
            continue

        actual_sha = sha256_file(bound_path)
        if actual_sha is None:
            errors.append(f"receipt bound file unreadable: {bound_key} ({bound_path})")
            continue

        if actual_sha.lower() != sha_value.lower():
            errors.append(f"receipt {bound_key} sha256 mismatch")
            continue

        result[match_field] = True
        try:
            payload = json.loads(bound_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"receipt bound file invalid JSON ({bound_key}): {exc.msg}")
            continue
        if not isinstance(payload, dict):
            errors.append(f"receipt bound file must be object ({bound_key})")
            continue
        loaded_payloads[bound_key] = payload

    consistency_payload = loaded_payloads.get("consistency_report")
    if consistency_payload is not None:
        if consistency_payload.get("freeze_status_consistency_passed") is not True:
            errors.append("receipt consistency report validation failed")

    publish_payload = loaded_payloads.get("publish_status")
    if publish_payload is not None:
        publish_state = str(publish_payload.get("publish_status") or "")
        if publish_state != "passed":
            errors.append(f"receipt publish_status must be passed, got {publish_state!r}")
        if publish_payload.get("publish_completed") is not True:
            errors.append("receipt publish_status requires publish_completed=true")
        if publish_state not in COMMITTED_PUBLISH_STATUSES:
            errors.append(f"receipt publish_status not committed: {publish_state!r}")

    freeze_payload = loaded_payloads.get("freeze_run_status")
    if freeze_payload is not None:
        if str(freeze_payload.get("freeze_status") or "") != "passed":
            errors.append("receipt freeze_run_status requires freeze_status=passed")
        if str(freeze_payload.get("freeze_completion_status") or "") != "passed":
            errors.append(
                "receipt freeze_run_status requires freeze_completion_status=passed"
            )
        if freeze_payload.get("exit_code") not in {0, "0"}:
            errors.append("receipt freeze_run_status requires exit_code=0")

    result["validation_passed"] = not errors
    result["errors"] = errors
    return result
