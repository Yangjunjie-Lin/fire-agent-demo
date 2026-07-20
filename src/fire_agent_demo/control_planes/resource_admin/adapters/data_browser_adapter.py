from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


MAX_SAMPLE_FILES = 10
MAX_SCHEMA_PREVIEW_BYTES = 64 * 1024
MAX_JSONL_SCHEMA_LINES = 5

ASSET_GROUPS = (
    ("runtime", "data/runtime"),
    ("raw", "data/raw"),
    ("interim", "data/interim"),
    ("processed", "data/processed"),
    ("processed_4a_cag_rules", "data/processed/4A_cag_rules"),
    ("processed_4b_fire_kg_graphrag", "data/processed/4B_fire_kg_graphrag"),
    ("processed_4c_dynamic_tools", "data/processed/4C_dynamic_tools"),
)

IGNORED_DIR_NAMES = {
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".git",
    ".venv",
    "venv",
}


def safe_relative_path(repo_root: Path, path: Path) -> str:
    root = repo_root.resolve()
    resolved = path.resolve()
    try:
        return resolved.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _empty_summary(repo_root: Path, relative_path: str, asset_group: str) -> dict[str, Any]:
    return {
        "asset_group": asset_group,
        "path": relative_path,
        "exists": False,
        "file_count": 0,
        "directory_count": 0,
        "total_size_kb": 0,
        "sample_files": [],
        "last_modified": None,
        "jsonl_record_count": 0,
        "top_level_schema_preview": None,
        "warnings": [f"Asset directory does not exist: {relative_path}"],
    }


def _iso_from_timestamp(timestamp: float | None) -> str | None:
    if timestamp is None:
        return None
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat(timespec="seconds")


def _value_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int) and not isinstance(value, bool):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "dict"
    return type(value).__name__


def _schema_from_value(value: Any, *, kind: str, sampled_records: int | None = None) -> dict[str, Any]:
    preview: dict[str, Any] = {
        "kind": kind,
        "top_level_type": _value_type(value),
    }
    if sampled_records is not None:
        preview["sampled_records"] = sampled_records
    if isinstance(value, dict):
        keys = sorted(str(key) for key in value.keys())
        preview["keys"] = keys[:50]
        preview["field_types"] = {str(key): _value_type(value[key]) for key in keys[:50]}
    elif isinstance(value, list):
        preview["item_count"] = len(value)
        if value:
            preview["sample_item_type"] = _value_type(value[0])
    return preview


def preview_json_schema(path: Path) -> dict[str, Any] | None:
    if path.stat().st_size > MAX_SCHEMA_PREVIEW_BYTES:
        return None
    with path.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    return _schema_from_value(payload, kind="json")


def preview_jsonl_schema(path: Path) -> dict[str, Any] | None:
    if path.stat().st_size > MAX_SCHEMA_PREVIEW_BYTES:
        return None

    records: list[Any] = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
            if len(records) >= MAX_JSONL_SCHEMA_LINES:
                break

    if not records:
        return {
            "kind": "jsonl",
            "sampled_records": 0,
            "top_level_type": "empty",
        }

    merged: dict[str, Any] = {}
    for record in records:
        if isinstance(record, dict):
            for key, value in record.items():
                merged.setdefault(str(key), value)
    if merged:
        return _schema_from_value(merged, kind="jsonl", sampled_records=len(records))
    return _schema_from_value(records[0], kind="jsonl", sampled_records=len(records))


def count_jsonl_records(path: Path) -> int:
    count = 0
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                count += 1
    return count


def _iter_group_entries(root: Path) -> list[Path]:
    entries: list[Path] = []
    for current_root, dir_names, file_names in os.walk(root):
        dir_names[:] = [name for name in dir_names if name not in IGNORED_DIR_NAMES]
        current_path = Path(current_root)
        entries.extend(current_path / name for name in dir_names)
        entries.extend(current_path / name for name in file_names)
    return entries


def summarize_asset_group(repo_root: Path, relative_path: str, asset_group: str) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    group_path = (repo_root / relative_path).resolve()
    try:
        group_path.relative_to(repo_root)
    except ValueError:
        return {
            **_empty_summary(repo_root, relative_path, asset_group),
            "warnings": [f"Asset path escapes repository root: {relative_path}"],
        }
    if not group_path.exists():
        return _empty_summary(repo_root, relative_path, asset_group)

    warnings: list[str] = []
    file_count = 0
    directory_count = 0
    total_size = 0
    last_modified_ts: float | None = None
    sample_files: list[str] = []
    jsonl_record_count = 0
    top_level_schema_preview: dict[str, Any] | None = None

    for item in _iter_group_entries(group_path):
        try:
            if item.is_symlink():
                try:
                    item.resolve().relative_to(repo_root)
                except ValueError:
                    warnings.append(f"Skipped symlink outside repository: {safe_relative_path(repo_root, item)}")
                    continue

            if item.is_dir():
                directory_count += 1
                continue

            if not item.is_file():
                continue

            file_count += 1
            stat = item.stat()
            total_size += stat.st_size
            if last_modified_ts is None or stat.st_mtime > last_modified_ts:
                last_modified_ts = stat.st_mtime

            relative_item = safe_relative_path(repo_root, item)
            if len(sample_files) < MAX_SAMPLE_FILES:
                sample_files.append(relative_item)

            suffix = item.suffix.lower()
            if suffix == ".jsonl":
                try:
                    jsonl_record_count += count_jsonl_records(item)
                except (OSError, UnicodeDecodeError) as exc:
                    warnings.append(f"Could not count JSONL records for {relative_item}: {exc}")
                if top_level_schema_preview is None:
                    try:
                        top_level_schema_preview = preview_jsonl_schema(item)
                    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                        warnings.append(f"Could not preview JSONL schema for {relative_item}: {exc}")
            elif suffix == ".json" and top_level_schema_preview is None:
                try:
                    top_level_schema_preview = preview_json_schema(item)
                except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                    warnings.append(f"Could not preview JSON schema for {relative_item}: {exc}")
        except OSError as exc:
            warnings.append(f"Could not inspect {safe_relative_path(repo_root, item)}: {exc}")

    return {
        "asset_group": asset_group,
        "path": safe_relative_path(repo_root, group_path),
        "exists": True,
        "file_count": file_count,
        "directory_count": directory_count,
        "total_size_kb": round(total_size / 1024, 2),
        "sample_files": sample_files,
        "last_modified": _iso_from_timestamp(last_modified_ts),
        "jsonl_record_count": jsonl_record_count,
        "top_level_schema_preview": top_level_schema_preview,
        "warnings": warnings,
    }


def build_data_asset_summary(repo_root: Path) -> dict[str, Any]:
    groups = {
        asset_group: summarize_asset_group(repo_root, relative_path, asset_group)
        for asset_group, relative_path in ASSET_GROUPS
    }
    warnings = [
        warning
        for group in groups.values()
        for warning in group.get("warnings", [])
    ]
    return {
        "stage": "admin_data_browser_readonly_adapter_v1",
        "read_only": True,
        "asset_groups": groups,
        "asset_group_order": [asset_group for asset_group, _ in ASSET_GROUPS],
        "warnings": warnings,
    }
