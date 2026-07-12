"""Batch transactional publish validation and status reporting."""

from __future__ import annotations

import hashlib
import json
import shutil
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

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
    errors: list[str] = field(default_factory=list)


def normalize_publish_mappings(
    mappings: Sequence[PublishMapping | tuple[Path, Path] | tuple[Path, Path, bool]],
) -> list[PublishMapping]:
    """Normalize legacy tuple maps into ``PublishMapping`` objects."""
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
    """Parse publish map from JSON list of ``{source, dest, required?}`` objects."""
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
    """Formal publish mappings from a validated staging root."""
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


def _path_is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _preflight_mappings(items: list[PublishItemState]) -> list[str]:
    errors: list[str] = []
    destinations: list[Path] = []
    for state in items:
        mapping = state.mapping
        src = mapping.source
        dest = mapping.destination
        if mapping.required and not src.exists():
            errors.append(f"required source missing: {src}")
        if not mapping.required and not src.exists():
            state.skipped_optional = True
            continue
        if src.exists() and dest.exists() and _path_is_within(dest, src):
            errors.append(f"destination must not be inside source: {dest} in {src}")
        if src.exists() and dest.exists() and _path_is_within(src, dest):
            errors.append(f"source must not be inside destination: {src} in {dest}")
        if dest in destinations:
            errors.append(f"duplicate destination: {dest}")
        destinations.append(dest)
        state.source_validated = src.exists()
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


def _digest_path(path: Path) -> str:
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
                parts.append(f"{rel}:{_digest_path(child)}")
        return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()
    return ""


def validate_publish_temp(
    mapping: PublishMapping,
    temp_path: Path,
) -> list[str]:
    """Structural validation for a prepared temp tree/file."""
    errors: list[str] = []
    if not temp_path.exists():
        errors.append(f"temp path missing: {temp_path}")
        return errors
    src = mapping.source
    if src.is_dir() and not temp_path.is_dir():
        errors.append("temp must be a directory when source is a directory")
    if src.is_file() and not temp_path.is_file():
        errors.append("temp must be a file when source is a file")
    if temp_path.is_file():
        try:
            json.loads(temp_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            if temp_path.suffix.lower() == ".json":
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
    """Post-publish semantic validation for a destination."""
    errors: list[str] = []
    if not destination_path.exists():
        errors.append(f"destination missing after swap: {destination_path}")
        return errors
    if destination_path.is_file():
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


def _rollback_swapped(items: list[PublishItemState]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    rollback_ok = True
    for state in reversed(items):
        if not state.destination_swapped and not state.backup_created:
            continue
        mapping = state.mapping
        dest = mapping.destination
        backup = state.backup_path
        temp = state.temp_path
        state.rolled_back = True
        try:
            if state.destination_swapped:
                if dest.exists():
                    failed = dest.with_name(f".{dest.name}.publish_failed_{int(time.time())}")
                    if failed.exists():
                        _remove_path(failed)
                    dest.rename(failed)
                if backup is not None and backup.exists():
                    backup.rename(dest)
            elif state.backup_created and backup is not None and backup.exists():
                if dest.exists():
                    _remove_path(dest)
                backup.rename(dest)
            if temp is not None and temp.exists():
                _remove_path(temp)
                state.temp_path = None
        except Exception as exc:  # noqa: BLE001
            rollback_ok = False
            errors.append(f"rollback failed for {dest}: {exc}")
    _cleanup_temps(items)
    return rollback_ok, errors


def transactional_publish_one(
    src: Path,
    dest: Path,
    *,
    validate_temp: ValidateCallback | None = None,
    validate_dest: ValidateCallback | None = None,
    remove_backup: bool = True,
    required: bool = True,
) -> dict[str, Any]:
    """Publish one mapping via the batch transaction engine."""
    report = transactional_publish_batch(
        [PublishMapping(source=src, destination=dest, required=required)],
        validate_temp=validate_temp,
        validate_dest=validate_dest,
        remove_backup=remove_backup,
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
) -> dict[str, Any]:
    """Publish all mappings as a single batch transaction."""
    normalized = normalize_publish_mappings(mappings)
    transaction_id = uuid.uuid4().hex
    stamp = time.strftime("%Y%m%d%H%M%S")
    items = [
        PublishItemState(mapping=m, source_required=m.required)
        for m in normalized
    ]

    report: dict[str, Any] = {
        "publish_status": "failed_preflight",
        "transaction_id": transaction_id,
        "mapping_count": len(normalized),
        "required_mapping_count": sum(1 for m in normalized if m.required),
        "prepared_count": 0,
        "swapped_count": 0,
        "validated_count": 0,
        "rollback_required": False,
        "rollback_attempted": False,
        "rollback_completed": False,
        "formal_artifacts_modified": False,
        "backup_paths_removed": False,
        "post_publish_validation_passed": False,
        "published_paths": [],
        "errors": [],
        "items": [],
    }

    preflight_errors = _preflight_mappings(items)
    if preflight_errors:
        report["errors"].extend(preflight_errors)
        report["items"] = [_item_report(state) for state in items]
        return report

    active = [state for state in items if not state.skipped_optional]

    # Phase 2: prepare all temps and validate before touching destinations.
    try:
        for state in active:
            mapping = state.mapping
            src = mapping.source
            dest = mapping.destination
            temp = dest.with_name(f".{dest.name}.publish_tmp_{stamp}")
            state.temp_path = temp
            _copy_to_temp(src, temp)
            state.temp_prepared = True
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

    # Phase 3: swap all destinations.
    swapped: list[PublishItemState] = []
    try:
        for state in active:
            mapping = state.mapping
            dest = mapping.destination
            temp = state.temp_path
            assert temp is not None
            backup = dest.with_name(f".{dest.name}.publish_bak_{stamp}")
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
        rollback_ok, rollback_errors = _rollback_swapped(active)
        report["rollback_completed"] = rollback_ok
        report["errors"].extend(rollback_errors)
        report["publish_status"] = "rollback_failed" if not rollback_ok else "rolled_back"
        report["items"] = [_item_report(state) for state in items]
        return report

    # Phase 4: post-validation for all swapped destinations.
    validation_errors: list[str] = []
    for state in swapped:
        mapping = state.mapping
        dest = mapping.destination
        dest_errors = (
            validate_dest(dest)
            if validate_dest is not None
            else validate_publish_destination(mapping, dest)
        )
        if dest_errors:
            validation_errors.extend(dest_errors)
        else:
            state.destination_validated = True
            report["validated_count"] += 1

    if validation_errors:
        report["errors"].extend(validation_errors)
        report["rollback_required"] = True
        report["rollback_attempted"] = True
        rollback_ok, rollback_errors = _rollback_swapped(swapped)
        report["rollback_completed"] = rollback_ok
        report["errors"].extend(rollback_errors)
        report["publish_status"] = "rollback_failed" if not rollback_ok else "rolled_back"
        report["post_publish_validation_passed"] = False
        report["items"] = [_item_report(state) for state in items]
        return report

    report["post_publish_validation_passed"] = True

    # Phase 5: commit — remove backups.
    if remove_backup:
        for state in swapped:
            backup = state.backup_path
            if backup is not None and backup.exists():
                _remove_path(backup)
        report["backup_paths_removed"] = True
    else:
        report["backup_paths_removed"] = False

    report["publish_status"] = "passed"
    report["formal_artifacts_modified"] = True
    report["published_paths"] = [
        str(state.mapping.destination).replace("\\", "/") for state in swapped
    ]
    report["items"] = [_item_report(state) for state in items]
    return report


def transactional_publish(
    mappings: PublishMap | Sequence[PublishMapping | tuple[Path, Path] | tuple[Path, Path, bool]],
    *,
    validate_temp: ValidateCallback | None = None,
    validate_dest: ValidateCallback | None = None,
    remove_backup: bool = True,
) -> dict[str, Any]:
    """Publish all mappings as one batch transaction."""
    return transactional_publish_batch(
        mappings,
        validate_temp=validate_temp,
        validate_dest=validate_dest,
        remove_backup=remove_backup,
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
