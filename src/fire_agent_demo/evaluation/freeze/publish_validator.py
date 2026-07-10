"""Helpers for transactional publish validation and status reporting."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any, Callable


PublishMap = list[tuple[Path, Path]]


def load_publish_map(payload: Any, *, root: Path | None = None) -> PublishMap:
    """Parse publish map from JSON list of ``{source, dest}`` objects or pairs."""
    mappings: PublishMap = []
    if not isinstance(payload, list):
        raise ValueError("publish map must be a JSON list")
    for item in payload:
        if isinstance(item, dict):
            src = Path(item["source"])
            dest = Path(item["dest"])
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            src = Path(item[0])
            dest = Path(item[1])
        else:
            raise ValueError(f"invalid publish map entry: {item!r}")
        if root is not None:
            if not src.is_absolute():
                src = root / src
            if not dest.is_absolute():
                dest = root / dest
        mappings.append((src, dest))
    return mappings


def default_publish_map(repo_root: Path, source_root: Path) -> PublishMap:
    """Hardcoded formal publish mappings from a validated staging root."""
    return [
        (
            source_root / "outputs" / "fireagent_bench_v1",
            repo_root / "outputs" / "fireagent_bench_v1",
        ),
        (
            source_root / "outputs" / "interop" / "test_public" / "smoke",
            repo_root / "outputs" / "interop" / "test_public" / "smoke",
        ),
        (
            source_root
            / "outputs"
            / "interop"
            / "test_public"
            / "formal"
            / "awaiting_real_model_predictions.json",
            repo_root
            / "outputs"
            / "interop"
            / "test_public"
            / "formal"
            / "awaiting_real_model_predictions.json",
        ),
        # Includes reports/ and manifests/paper_artifact_manifest.json.
        (
            source_root / "artifacts" / "fireagent_bench_v1" / "paper",
            repo_root / "artifacts" / "fireagent_bench_v1" / "paper",
        ),
        (
            source_root / "artifacts" / "firebench_interop_v1",
            repo_root / "artifacts" / "firebench_interop_v1",
        ),
    ]


def write_publish_status(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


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


def transactional_publish_one(
    src: Path,
    dest: Path,
    *,
    validate_temp: Callable[[Path], list[str]] | None = None,
    validate_dest: Callable[[Path], list[str]] | None = None,
    remove_backup: bool = True,
) -> dict[str, Any]:
    """Publish one path using sibling-temp + rename + backup restore.

    Never uses ``rmtree(dest) + copytree(src, dest)`` as the publish path.
    """
    result: dict[str, Any] = {
        "source": str(src).replace("\\", "/"),
        "dest": str(dest).replace("\\", "/"),
        "publish_status": "pending",
        "rollback_required": False,
        "backup_path": None,
        "temp_path": None,
        "errors": [],
    }

    if not src.exists():
        result["publish_status"] = "skipped_missing_source"
        return result

    dest.parent.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d%H%M%S")
    temp = dest.with_name(f".{dest.name}.publish_tmp_{stamp}")
    backup = dest.with_name(f".{dest.name}.publish_bak_{stamp}")
    result["temp_path"] = str(temp).replace("\\", "/")
    result["backup_path"] = str(backup).replace("\\", "/")

    backup_created = False
    renamed_to_dest = False

    try:
        if temp.exists():
            if temp.is_dir():
                shutil.rmtree(temp)
            else:
                temp.unlink()

        _copy_to_temp(src, temp)

        if validate_temp is not None:
            temp_errors = validate_temp(temp)
            if temp_errors:
                raise RuntimeError(f"temp validation failed: {temp_errors}")

        if dest.exists():
            if backup.exists():
                if backup.is_dir():
                    shutil.rmtree(backup)
                else:
                    backup.unlink()
            dest.rename(backup)
            backup_created = True

        temp.rename(dest)
        renamed_to_dest = True

        if validate_dest is not None:
            dest_errors = validate_dest(dest)
            if dest_errors:
                raise RuntimeError(f"post-publish validation failed: {dest_errors}")

        if backup_created and remove_backup and backup.exists():
            if backup.is_dir():
                shutil.rmtree(backup)
            else:
                backup.unlink()
            result["backup_removed"] = True
        else:
            result["backup_removed"] = False

        result["publish_status"] = "passed"
        result["rollback_required"] = False
        return result

    except Exception as exc:  # noqa: BLE001 - convert to structured publish failure
        result["errors"].append(str(exc))
        result["publish_status"] = "rolled_back"
        result["rollback_required"] = True

        # Restore backup if we already swapped dest away.
        try:
            if renamed_to_dest and dest.exists():
                # Move failed dest aside, then restore backup.
                failed = dest.with_name(f".{dest.name}.publish_failed_{stamp}")
                if failed.exists():
                    if failed.is_dir():
                        shutil.rmtree(failed)
                    else:
                        failed.unlink()
                dest.rename(failed)
            if backup_created and backup.exists():
                backup.rename(dest)
            elif not dest.exists() and temp.exists() and not renamed_to_dest:
                # Never replaced dest; just drop temp.
                pass
        except Exception as restore_exc:  # noqa: BLE001
            result["errors"].append(f"restore failed: {restore_exc}")

        # Cleanup temp if still present.
        try:
            if temp.exists():
                if temp.is_dir():
                    shutil.rmtree(temp)
                else:
                    temp.unlink()
        except Exception:
            pass

        return result


def transactional_publish(
    mappings: PublishMap,
    *,
    validate_temp: Callable[[Path], list[str]] | None = None,
    validate_dest: Callable[[Path], list[str]] | None = None,
    remove_backup: bool = True,
) -> dict[str, Any]:
    """Publish all mappings transactionally; stop and report on first failure."""
    published: list[dict[str, Any]] = []
    all_passed = True
    for src, dest in mappings:
        if not src.exists():
            published.append(
                {
                    "source": str(src).replace("\\", "/"),
                    "dest": str(dest).replace("\\", "/"),
                    "publish_status": "skipped_missing_source",
                    "rollback_required": False,
                    "errors": [],
                }
            )
            continue
        item = transactional_publish_one(
            src,
            dest,
            validate_temp=validate_temp,
            validate_dest=validate_dest,
            remove_backup=remove_backup,
        )
        published.append(item)
        if item["publish_status"] not in {"passed", "skipped_missing_source"}:
            all_passed = False
            break

    backup_paths_removed = all(
        item.get("backup_removed", True)
        for item in published
        if item.get("publish_status") == "passed"
    )
    return {
        "publish_status": "passed" if all_passed else "rolled_back",
        "rollback_required": not all_passed,
        "published_paths": [
            item["dest"] for item in published if item.get("publish_status") == "passed"
        ],
        "backup_paths_removed": backup_paths_removed if all_passed else False,
        "post_publish_validation_passed": all_passed,
        "items": published,
    }
