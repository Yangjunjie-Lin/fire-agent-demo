"""Batch transactional publish validation and status reporting."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from fire_agent_demo.evaluation.freeze.publish_lock import (
    DEFAULT_LOCK_PATH,
    PublishLockResult,
    acquire_publish_lock,
    release_publish_lock,
)

PublishMap = list[tuple[Path, Path]]
ValidateCallback = Callable[[Path], list[str]]


@dataclass(frozen=True)
class PublishMapping:
    source: Path
    destination: Path
    required: bool = True


@dataclass
class PublishItemState:
    mapping: PublishMapping
    transaction_id: str = ""
    temp_path: Path | None = None
    backup_path: Path | None = None
    source_required: bool = True
    source_validated: bool = False
    temp_prepared: bool = False
    temp_validated: bool = False
    backup_created: bool = False
    destination_swapped: bool = False
    destination_validated: bool = False
    rolled_back: bool = False
    skipped_optional: bool = False
    source_digest: str = ""
    temp_digest: str = ""
    destination_digest: str = ""
    errors: list[str] = field(default_factory=list)


def normalize_publish_mappings(
    mappings: Sequence[PublishMapping | tuple[Path, Path] | tuple[Path, Path, bool]],
) -> list[PublishMapping]:
    normalized: list[PublishMapping] = []
    for item in mappings:
        if isinstance(item, PublishMapping):
            normalized.append(item)
        elif isinstance(item, tuple):
            if len(item) == 2:
                src, dest = item
                normalized.append(PublishMapping(source=Path(src), destination=Path(dest)))
            elif len(item) == 3:
                src, dest, required = item
                normalized.append(
                    PublishMapping(
                        source=Path(src),
                        destination=Path(dest),
                        required=bool(required),
                    )
                )
            else:
                raise ValueError(f"invalid publish mapping tuple: {item!r}")
        else:
            raise ValueError(f"invalid publish mapping entry: {item!r}")
    return normalized


def load_publish_map(payload: Any, *, root: Path | None = None) -> list[PublishMapping]:
    if not isinstance(payload, list):
        raise ValueError("publish map must be a JSON list")
    mappings: list[PublishMapping] = []
    for item in payload:
        if isinstance(item, dict):
            src = Path(item["source"])
            dest = Path(item["dest"])
            required = bool(item.get("required", True))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            src = Path(item[0])
            dest = Path(item[1])
            required = bool(item[2]) if len(item) >= 3 else True
        else:
            raise ValueError(f"invalid publish map entry: {item!r}")
        if root is not None:
            if not src.is_absolute():
                src = root / src
            if not dest.is_absolute():
                dest = root / dest
        mappings.append(PublishMapping(source=src, destination=dest, required=required))
    return mappings


def default_publish_map(repo_root: Path, source_root: Path) -> list[PublishMapping]:
    return [
        PublishMapping(
            source=source_root / "outputs" / "fireagent_bench_v1",
            destination=repo_root / "outputs" / "fireagent_bench_v1",
            required=True,
        ),
        PublishMapping(
            source=source_root
            / "outputs"
            / "interop"
            / "test_public"
            / "formal"
            / "awaiting_real_model_predictions.json",
            destination=repo_root
            / "outputs"
            / "interop"
            / "test_public"
            / "formal"
            / "awaiting_real_model_predictions.json",
            required=True,
        ),
        PublishMapping(
            source=source_root / "artifacts" / "fireagent_bench_v1" / "paper",
            destination=repo_root / "artifacts" / "fireagent_bench_v1" / "paper",
            required=True,
        ),
        PublishMapping(
            source=source_root / "artifacts" / "firebench_interop_v1",
            destination=repo_root / "artifacts" / "firebench_interop_v1",
            required=True,
        ),
        PublishMapping(
            source=source_root / "outputs" / "interop" / "test_public" / "smoke",
            destination=repo_root / "outputs" / "interop" / "test_public" / "smoke",
            required=False,
        ),
    ]


def write_publish_status(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _norm_path(path: Path) -> str:
    return os.path.normcase(str(path.resolve(strict=False)))


def _path_is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=False).relative_to(parent.resolve(strict=False))
        return True
    except ValueError:
        return False


def digest_path(path: Path) -> str:
    """Stable SHA-256 digest for a publish file or directory tree."""
    if path.is_file():
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    if path.is_dir():
        parts: list[str] = []
        for child in sorted(path.rglob("*")):
            if child.is_file():
                rel = child.relative_to(path).as_posix()
                parts.append(f"{rel}:{digest_path(child)}")
        return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()
    return hashlib.sha256(b"").hexdigest()


def _preflight_mappings(items: list[PublishItemState]) -> list[str]:
    errors: list[str] = []
    active_candidates: list[PublishItemState] = []

    for state in items:
        mapping = state.mapping
        src = mapping.source
        dest = mapping.destination
        if mapping.required and not src.exists():
            errors.append(f"required source missing: {src}")
        if not mapping.required and not src.exists():
            state.skipped_optional = True
            continue
        if src.exists() and _path_is_within(dest, src):
            errors.append(
                f"destination_or_transaction_path_inside_source: {dest} in {src}"
            )
        if src.exists() and _path_is_within(src, dest):
            errors.append(f"source must not be inside destination: {src} in {dest}")
        state.source_validated = src.exists()
        active_candidates.append(state)

    active = [state for state in active_candidates if not state.skipped_optional]
    transaction_id = active[0].transaction_id if active else "preflight"
    for state in active:
        dest = state.mapping.destination
        temp = dest.with_name(f".{dest.name}.publish_tmp_{transaction_id}")
        backup = dest.with_name(f".{dest.name}.publish_bak_{transaction_id}")
        failed = dest.with_name(f".{dest.name}.publish_failed_{transaction_id}")
        state.temp_path = temp
        state.backup_path = backup
        for label, tx_path in (
            ("temp", temp),
            ("backup", backup),
            ("failed", failed),
        ):
            for other in active:
                other_src = other.mapping.source
                if other_src.exists() and _path_is_within(tx_path, other_src):
                    errors.append(
                        f"destination_or_transaction_path_inside_source: {label} {tx_path} in {other_src}"
                    )
            for other in active:
                other_dest = other.mapping.destination
                if _path_is_within(tx_path, other_dest) or _path_is_within(
                    other_dest, tx_path
                ):
                    if tx_path != other_dest:
                        errors.append(
                            f"transaction path overlap: {label} {tx_path} vs {other_dest}"
                        )
    for idx, left in enumerate(active):
        left_src = left.mapping.source
        left_dest = left.mapping.destination
        left_src_norm = _norm_path(left_src)
        left_dest_norm = _norm_path(left_dest)
        for right in active[idx + 1 :]:
            right_src = right.mapping.source
            right_dest = right.mapping.destination
            right_src_norm = _norm_path(right_src)
            right_dest_norm = _norm_path(right_dest)
            if left_dest_norm == right_dest_norm:
                errors.append(
                    f"duplicate destination: {left.mapping.destination} and {right.mapping.destination}"
                )
            if _path_is_within(left.mapping.destination, right.mapping.destination):
                errors.append(
                    f"destination overlap: {left.mapping.destination} inside {right.mapping.destination}"
                )
            if _path_is_within(right.mapping.destination, left.mapping.destination):
                errors.append(
                    f"destination overlap: {right.mapping.destination} inside {left.mapping.destination}"
                )
            if left_src_norm == right_dest_norm or right_src_norm == left_dest_norm:
                errors.append(
                    f"source equals another destination: {left_src} / {right_dest}"
                )
            if _path_is_within(left_src, right.mapping.destination):
                errors.append(
                    f"source inside another destination: {left_src} in {right.mapping.destination}"
                )
            if _path_is_within(right_src, left.mapping.destination):
                errors.append(
                    f"source inside another destination: {right_src} in {left.mapping.destination}"
                )
            if _path_is_within(left.mapping.destination, right_src):
                errors.append(
                    f"destination inside another source: {left.mapping.destination} in {right_src}"
                )
            if _path_is_within(right.mapping.destination, left_src):
                errors.append(
                    f"destination inside another source: {right.mapping.destination} in {left_src}"
                )
    return errors


def _copy_to_temp(src: Path, temp_dest: Path) -> None:
    if src.is_dir():
        if temp_dest.exists():
            raise FileExistsError(f"temp destination already exists: {temp_dest}")
        shutil.copytree(src, temp_dest)
    elif src.is_file():
        temp_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, temp_dest)
    else:
        raise FileNotFoundError(f"publish source missing: {src}")


def _remove_path(path: Path) -> None:
    if not path.exists():
        return
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def validate_publish_temp(
    mapping: PublishMapping,
    temp_path: Path,
) -> list[str]:
    errors: list[str] = []
    if not temp_path.exists():
        errors.append(f"temp path missing: {temp_path}")
        return errors
    src = mapping.source
    if src.is_dir() and not temp_path.is_dir():
        errors.append("temp must be a directory when source is a directory")
    if src.is_file() and not temp_path.is_file():
        errors.append("temp must be a file when source is a file")
    if temp_path.is_file() and temp_path.suffix.lower() == ".json":
        try:
            json.loads(temp_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"temp JSON invalid: {exc}")
    if temp_path.is_dir():
        manifest = temp_path / "manifests" / "paper_artifact_manifest.json"
        if mapping.destination.name == "paper" and not manifest.is_file():
            errors.append("paper temp missing manifests/paper_artifact_manifest.json")
        registry = temp_path / "result_registry.json"
        if mapping.destination.name == "fireagent_bench_v1" and not registry.is_file():
            errors.append("fireagent_bench_v1 temp missing result_registry.json")
    return errors


def validate_publish_destination(
    mapping: PublishMapping,
    destination_path: Path,
) -> list[str]:
    errors: list[str] = []
    if not destination_path.exists():
        errors.append(f"destination missing after swap: {destination_path}")
        return errors
    if destination_path.is_file():
        if destination_path.suffix.lower() == ".json":
            try:
                payload = json.loads(destination_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                return [f"destination JSON invalid: {exc}"]
            if destination_path.name == "awaiting_real_model_predictions.json":
                if payload.get("formal_result") is True:
                    errors.append("awaiting file must not set formal_result=true")
        return errors
    if destination_path.is_dir():
        manifest = destination_path / "manifests" / "paper_artifact_manifest.json"
        if mapping.destination.name == "paper":
            if not manifest.is_file():
                errors.append("paper destination missing paper_artifact_manifest.json")
            else:
                try:
                    json.loads(manifest.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    errors.append(f"paper manifest unreadable: {exc}")
        if "firebench_interop" in destination_path.as_posix():
            for path in destination_path.rglob("*.json"):
                try:
                    payload = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if payload.get("formal_result") is True and str(
                    payload.get("provider") or payload.get("model_id") or ""
                ).lower().startswith("mock"):
                    errors.append(
                        f"mock provider cannot be formal_result=true: {path.name}"
                    )
    return errors


def _cleanup_temps(items: Iterable[PublishItemState]) -> None:
    for state in items:
        if state.temp_path is not None:
            _remove_path(state.temp_path)
            state.temp_path = None


def _backup_owned_by_transaction(backup: Path, transaction_id: str) -> bool:
    name = backup.name
    return f".publish_bak_{transaction_id}" in name


def cleanup_backups(
    states: Iterable[PublishItemState],
    *,
    transaction_id: str,
    retries: int = 3,
    retry_delay_seconds: float = 0.1,
) -> tuple[bool, list[str]]:
    cleanup_errors: list[str] = []
    for state in states:
        backup = state.backup_path
        if backup is None or not backup.exists():
            continue
        if not _backup_owned_by_transaction(backup, transaction_id):
            cleanup_errors.append(f"refusing to delete unknown backup: {backup}")
            continue
        removed = False
        for attempt in range(max(1, retries)):
            try:
                _remove_path(backup)
                removed = True
                break
            except Exception as exc:  # noqa: BLE001
                if attempt + 1 >= retries:
                    cleanup_errors.append(
                        f"failed to remove backup {backup}: {exc}"
                    )
                else:
                    time.sleep(retry_delay_seconds)
        if not removed and backup.exists():
            cleanup_errors.append(f"backup still present after retries: {backup}")
    return not cleanup_errors, cleanup_errors


def _rollback_swapped(
    items: list[PublishItemState],
    *,
    transaction_id: str,
) -> tuple[bool, list[str]]:
    errors: list[str] = []
    rollback_ok = True
    for state in reversed(items):
        if not state.destination_swapped and not state.backup_created:
            continue
        mapping = state.mapping
        dest = mapping.destination
        backup = state.backup_path
        temp = state.temp_path
        failed_path: Path | None = None
        item_rollback_ok = True
        try:
            if state.destination_swapped:
                if dest.exists():
                    failed_path = dest.with_name(
                        f".{dest.name}.publish_failed_{transaction_id}"
                    )
                    if failed_path.exists():
                        _remove_path(failed_path)
                    dest.rename(failed_path)
                if backup is not None and backup.exists():
                    backup.rename(dest)
                if failed_path is not None and failed_path.exists():
                    _remove_path(failed_path)
            elif state.backup_created and backup is not None and backup.exists():
                if dest.exists():
                    _remove_path(dest)
                backup.rename(dest)
            if temp is not None and temp.exists():
                _remove_path(temp)
                state.temp_path = None
            for residue in (temp, backup, failed_path):
                if residue is not None and residue.exists():
                    item_rollback_ok = False
                    msg = f"rollback residue remains: {residue}"
                    state.errors.append(msg)
                    errors.append(msg)
        except Exception as exc:  # noqa: BLE001
            item_rollback_ok = False
            msg = f"rollback failed for {dest}: {exc}"
            state.errors.append(str(exc))
            errors.append(msg)
        state.rolled_back = item_rollback_ok
        if not item_rollback_ok:
            rollback_ok = False
    try:
        _cleanup_temps(items)
    except Exception as exc:  # noqa: BLE001
        rollback_ok = False
        errors.append(f"rollback temp cleanup failed: {exc}")
    return rollback_ok, errors


def build_publish_report(
    *,
    transaction_id: str,
    publish_status: str,
    mapping_count: int = 0,
    required_mapping_count: int = 0,
    error: str | None = None,
) -> dict[str, Any]:
    """Build a complete publish report with standard fields for all exit paths."""
    report = _base_report(transaction_id, mapping_count, required_mapping_count)
    report["publish_status"] = publish_status
    if publish_status == "rollback_failed":
        report["rollback_attempted"] = True
        report["rollback_completed"] = False
        report["formal_artifacts_modified"] = True
    elif publish_status == "rolled_back":
        report["rollback_attempted"] = True
        report["rollback_completed"] = True
        report["formal_artifacts_modified"] = False
    elif publish_status == "preparation_failed":
        report["formal_artifacts_modified"] = False
    if error:
        report["errors"].append(error)
    return report


def _base_report(transaction_id: str, mapping_count: int, required_count: int) -> dict[str, Any]:
    return {
        "publish_status": "failed_preflight",
        "transaction_id": transaction_id,
        "mapping_count": mapping_count,
        "required_mapping_count": required_count,
        "prepared_count": 0,
        "swapped_count": 0,
        "validated_count": 0,
        "publish_completed": False,
        "publish_attempted": False,
        "rollback_required": False,
        "rollback_attempted": False,
        "rollback_completed": False,
        "formal_artifacts_modified": False,
        "backup_paths_removed": False,
        "backup_cleanup_attempted": False,
        "backup_cleanup_completed": False,
        "cleanup_warning": False,
        "cleanup_errors": [],
        "post_publish_validation_passed": False,
        "lock_acquired": False,
        "lock_path": None,
        "lock_released": False,
        "lock_release_error": None,
        "lock_warning": False,
        "published_paths": [],
        "errors": [],
        "items": [],
    }


def transactional_publish_one(
    src: Path,
    dest: Path,
    *,
    validate_temp: ValidateCallback | None = None,
    validate_dest: ValidateCallback | None = None,
    remove_backup: bool = True,
    required: bool = True,
    repo_root: Path | None = None,
    source_commit_sha: str | None = None,
    use_lock: bool = True,
) -> dict[str, Any]:
    report = transactional_publish_batch(
        [PublishMapping(source=src, destination=dest, required=required)],
        validate_temp=validate_temp,
        validate_dest=validate_dest,
        remove_backup=remove_backup,
        repo_root=repo_root,
        source_commit_sha=source_commit_sha,
        use_lock=use_lock,
    )
    if report["items"]:
        return report["items"][0]
    return {
        "source": str(src).replace("\\", "/"),
        "dest": str(dest).replace("\\", "/"),
        "publish_status": report["publish_status"],
        "rollback_required": report.get("rollback_required", False),
        "errors": report.get("errors", []),
    }


def transactional_publish_batch(
    mappings: Sequence[PublishMapping | tuple[Path, Path] | tuple[Path, Path, bool]],
    *,
    validate_temp: ValidateCallback | None = None,
    validate_dest: ValidateCallback | None = None,
    remove_backup: bool = True,
    repo_root: Path | None = None,
    source_commit_sha: str | None = None,
    use_lock: bool = True,
    lock_path: Path | None = None,
    transaction_id: str | None = None,
) -> dict[str, Any]:
    normalized = normalize_publish_mappings(mappings)
    transaction_id = transaction_id or uuid.uuid4().hex
    items = [
        PublishItemState(mapping=m, source_required=m.required, transaction_id=transaction_id)
        for m in normalized
    ]
    report = _base_report(
        transaction_id,
        len(normalized),
        sum(1 for m in normalized if m.required),
    )

    lock_result: PublishLockResult | None = None
    resolved_lock = lock_path
    if use_lock:
        if resolved_lock is None:
            root = repo_root or Path.cwd()
            resolved_lock = root / DEFAULT_LOCK_PATH
        lock_result = acquire_publish_lock(
            lock_path=resolved_lock,
            transaction_id=transaction_id,
            source_commit_sha=source_commit_sha,
        )
        report["lock_path"] = lock_result.lock_path
        if not lock_result.acquired:
            report["publish_status"] = "lock_conflict"
            report["errors"].append(lock_result.error or "publish lock conflict")
            if lock_result.existing is not None:
                report["errors"].append(
                    f"existing lock transaction_id={lock_result.existing.transaction_id}"
                )
            report["items"] = [_item_report(state) for state in items]
            return report
        report["lock_acquired"] = True

    def _release_lock() -> None:
        if lock_result is None:
            if not use_lock:
                report["lock_released"] = True
            return
        if resolved_lock is None or not lock_result.acquired:
            return
        try:
            release = release_publish_lock(
                lock_path=resolved_lock,
                transaction_id=transaction_id,
            )
            report["lock_released"] = release.released
            if release.release_error:
                report["lock_release_error"] = release.release_error
                report["lock_warning"] = True
        except Exception as exc:  # noqa: BLE001
            report["lock_released"] = False
            report["lock_release_error"] = str(exc)
            report["lock_warning"] = True

    def _finalize_publish_status() -> None:
        if not report.get("publish_completed"):
            return
        if report.get("lock_warning"):
            if report.get("publish_status") == "passed_with_cleanup_warning":
                report["publish_status"] = "passed_with_post_commit_warning"
            elif report.get("publish_status") == "passed":
                report["publish_status"] = "passed_with_lock_warning"

    try:
        preflight_errors = _preflight_mappings(items)
        if preflight_errors:
            report["errors"].extend(preflight_errors)
            report["items"] = [_item_report(state) for state in items]
            return report

        report["publish_attempted"] = True
        active = [state for state in items if not state.skipped_optional]

        try:
            for state in active:
                mapping = state.mapping
                src = mapping.source
                dest = mapping.destination
                state.source_digest = digest_path(src)
                temp = dest.with_name(f".{dest.name}.publish_tmp_{transaction_id}")
                state.temp_path = temp
                _copy_to_temp(src, temp)
                state.temp_prepared = True
                state.temp_digest = digest_path(temp)
                if state.temp_digest != state.source_digest:
                    raise RuntimeError(
                        f"temp digest mismatch for {dest}: source={state.source_digest} temp={state.temp_digest}"
                    )
                temp_errors = (
                    validate_temp(temp)
                    if validate_temp is not None
                    else validate_publish_temp(mapping, temp)
                )
                if temp_errors:
                    raise RuntimeError(
                        f"temp validation failed for {dest}: {temp_errors}"
                    )
                state.temp_validated = True
                report["prepared_count"] += 1
        except Exception as exc:  # noqa: BLE001
            report["errors"].append(str(exc))
            _cleanup_temps(active)
            report["publish_status"] = "preparation_failed"
            report["items"] = [_item_report(state) for state in items]
            return report

        swapped: list[PublishItemState] = []
        try:
            for state in active:
                mapping = state.mapping
                dest = mapping.destination
                temp = state.temp_path
                assert temp is not None
                backup = dest.with_name(f".{dest.name}.publish_bak_{transaction_id}")
                state.backup_path = backup
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    if backup.exists():
                        _remove_path(backup)
                    dest.rename(backup)
                    state.backup_created = True
                temp.rename(dest)
                state.destination_swapped = True
                swapped.append(state)
                report["swapped_count"] += 1
        except Exception as exc:  # noqa: BLE001
            report["errors"].append(f"swap failed: {exc}")
            report["rollback_required"] = True
            report["rollback_attempted"] = True
            rollback_ok, rollback_errors = _rollback_swapped(
                active,
                transaction_id=transaction_id,
            )
            report["rollback_completed"] = rollback_ok
            report["errors"].extend(rollback_errors)
            report["publish_status"] = "rollback_failed" if not rollback_ok else "rolled_back"
            report["formal_artifacts_modified"] = report["publish_status"] == "rollback_failed"
            report["items"] = [_item_report(state) for state in items]
            return report

        validation_errors: list[str] = []
        for state in swapped:
            mapping = state.mapping
            dest = mapping.destination
            current_errors: list[str] = []
            state.destination_digest = digest_path(dest)
            if state.destination_digest != state.source_digest:
                current_errors.append(
                    f"destination digest mismatch for {dest}: "
                    f"source={state.source_digest} destination={state.destination_digest}"
                )
            dest_errors = (
                validate_dest(dest)
                if validate_dest is not None
                else validate_publish_destination(mapping, dest)
            )
            if dest_errors:
                current_errors.extend(dest_errors)
            if current_errors:
                validation_errors.extend(current_errors)
                state.errors.extend(current_errors)
            else:
                state.destination_validated = True
                report["validated_count"] += 1

        if validation_errors:
            report["errors"].extend(validation_errors)
            report["rollback_required"] = True
            report["rollback_attempted"] = True
            rollback_ok, rollback_errors = _rollback_swapped(
                active,
                transaction_id=transaction_id,
            )
            report["rollback_completed"] = rollback_ok
            report["errors"].extend(rollback_errors)
            report["publish_status"] = "rollback_failed" if not rollback_ok else "rolled_back"
            report["formal_artifacts_modified"] = report["publish_status"] == "rollback_failed"
            report["post_publish_validation_passed"] = False
            report["items"] = [_item_report(state) for state in items]
            return report

        report["post_publish_validation_passed"] = True
        report["publish_completed"] = True
        report["formal_artifacts_modified"] = True
        report["published_paths"] = [
            str(state.mapping.destination).replace("\\", "/") for state in swapped
        ]

        if remove_backup:
            report["backup_cleanup_attempted"] = True
            cleanup_ok, cleanup_errors = cleanup_backups(
                swapped,
                transaction_id=transaction_id,
            )
            report["backup_cleanup_completed"] = cleanup_ok
            report["backup_paths_removed"] = cleanup_ok
            if cleanup_ok:
                report["publish_status"] = "passed"
            else:
                report["cleanup_warning"] = True
                report["cleanup_errors"] = cleanup_errors
                report["errors"].extend(cleanup_errors)
                report["publish_status"] = "passed_with_cleanup_warning"
        else:
            report["backup_paths_removed"] = False
            report["publish_status"] = "passed"

        report["items"] = [_item_report(state) for state in items]
        _finalize_publish_status()
        return report
    except Exception as exc:  # noqa: BLE001
        report["errors"].append(str(exc))
        swapped_any = report.get("swapped_count", 0) > 0 or any(
            state.destination_swapped for state in items
        )
        if swapped_any:
            report["rollback_required"] = True
            report["rollback_attempted"] = True
            rollback_ok, rollback_errors = _rollback_swapped(
                [state for state in items if not state.skipped_optional],
                transaction_id=transaction_id,
            )
            report["rollback_completed"] = rollback_ok
            report["errors"].extend(rollback_errors)
            report["publish_status"] = "rollback_failed" if not rollback_ok else "rolled_back"
            report["formal_artifacts_modified"] = report["publish_status"] == "rollback_failed"
            report["post_publish_validation_passed"] = False
        else:
            _cleanup_temps([state for state in items if not state.skipped_optional])
            report["publish_status"] = "preparation_failed"
            report["formal_artifacts_modified"] = False
        report["items"] = [_item_report(state) for state in items]
        return report
    finally:
        _release_lock()
        _finalize_publish_status()


def transactional_publish(
    mappings: PublishMap | Sequence[PublishMapping | tuple[Path, Path] | tuple[Path, Path, bool]],
    *,
    validate_temp: ValidateCallback | None = None,
    validate_dest: ValidateCallback | None = None,
    remove_backup: bool = True,
    repo_root: Path | None = None,
    source_commit_sha: str | None = None,
    use_lock: bool = True,
) -> dict[str, Any]:
    return transactional_publish_batch(
        mappings,
        validate_temp=validate_temp,
        validate_dest=validate_dest,
        remove_backup=remove_backup,
        repo_root=repo_root,
        source_commit_sha=source_commit_sha,
        use_lock=use_lock,
    )


def _item_report(state: PublishItemState) -> dict[str, Any]:
    mapping = state.mapping
    payload = {
        "source": str(mapping.source).replace("\\", "/"),
        "dest": str(mapping.destination).replace("\\", "/"),
        "required": mapping.required,
        "source_required": state.source_required,
        "source_validated": state.source_validated,
        "temp_prepared": state.temp_prepared,
        "temp_validated": state.temp_validated,
        "backup_created": state.backup_created,
        "destination_swapped": state.destination_swapped,
        "destination_validated": state.destination_validated,
        "rolled_back": state.rolled_back,
        "skipped_optional_source": state.skipped_optional,
        "source_digest": state.source_digest,
        "temp_digest": state.temp_digest,
        "destination_digest": state.destination_digest,
        "source_temp_digest_match": (
            bool(state.source_digest)
            and state.source_digest == state.temp_digest
        ),
        "source_destination_digest_match": (
            bool(state.source_digest)
            and state.source_digest == state.destination_digest
        ),
        "temp_path": str(state.temp_path).replace("\\", "/") if state.temp_path else None,
        "backup_path": str(state.backup_path).replace("\\", "/") if state.backup_path else None,
        "errors": list(state.errors),
    }
    if state.skipped_optional:
        payload["publish_status"] = "skipped_optional_source"
    elif state.destination_validated and state.destination_swapped:
        payload["publish_status"] = "passed"
    elif state.rolled_back:
        payload["publish_status"] = "rolled_back"
    elif state.temp_validated:
        payload["publish_status"] = "preparation_failed"
    elif state.source_validated:
        payload["publish_status"] = "pending"
    else:
        payload["publish_status"] = "failed_preflight"
    return payload


# Backward-compatible alias used by tests.
_digest_path = digest_path
