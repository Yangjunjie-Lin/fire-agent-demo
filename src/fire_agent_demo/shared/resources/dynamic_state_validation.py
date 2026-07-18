"""Validate Operational State Context dynamic-state snapshots before pipeline execution."""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from fire_agent_demo.shared.paths import PROJECT_ROOT

SCHEMA_VERSION = "fireagent-dynamic-state-v1"
SCHEMA_PATH = (
    PROJECT_ROOT / "schemas" / "dynamic_state_v1" / "dynamic_state.schema.json"
)
OBJECT_FIELDS = ("routes", "sensors", "equipment", "resources", "occupancy")
ISO_TIMESTAMP_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?)?$"
)


class DynamicStateValidationError(ValueError):
    """Invalid dynamic-state snapshot."""


def _load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _field_prefix(case_id: str | None, source_kind: str, field: str) -> str:
    case_part = f"{case_id} " if case_id else ""
    return f"{case_part}dynamic_state[{source_kind}].{field}"


def _contains_non_finite(value: Any, *, path: str) -> list[str]:
    errors: list[str] = []
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        errors.append(f"{path}: NaN/Infinity are not allowed")
    elif isinstance(value, dict):
        for key, child in value.items():
            errors.extend(
                _contains_non_finite(child, path=f"{path}.{key}" if path else str(key))
            )
    elif isinstance(value, list):
        for index, child in enumerate(value):
            errors.extend(_contains_non_finite(child, path=f"{path}[{index}]"))
    return errors


def _parse_iso_timestamp(value: str) -> datetime | None:
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def validate_dynamic_state_snapshot(
    snapshot: dict[str, Any] | None,
    *,
    source_kind: str,
    case_id: str | None = None,
    allow_missing_timestamp: bool = False,
    formal_mode: bool = False,
    auto_fill: bool = False,
) -> dict[str, Any] | None:
    """Validate a dynamic-state snapshot.

    Returns the (possibly auto-filled) snapshot dict, or None when input is None.
    Raises DynamicStateValidationError on failure. Error messages include case_id,
    source kind, and field name.
    """

    if snapshot is None:
        return None
    if not isinstance(snapshot, dict):
        raise DynamicStateValidationError(
            _field_prefix(case_id, source_kind, "root")
            + ": snapshot must be a JSON object"
        )

    working = dict(snapshot)
    may_autofill = auto_fill and not formal_mode
    if may_autofill:
        if not working.get("schema_version"):
            working["schema_version"] = SCHEMA_VERSION
        if "is_realtime" not in working:
            working["is_realtime"] = False

    errors: list[str] = []

    schema_version = working.get("schema_version")
    if formal_mode and not schema_version:
        errors.append(
            _field_prefix(case_id, source_kind, "schema_version")
            + ": required in formal_mode (auto-fill disabled)"
        )
    elif schema_version not in (None, SCHEMA_VERSION) and schema_version != SCHEMA_VERSION:
        errors.append(
            _field_prefix(case_id, source_kind, "schema_version")
            + f": expected {SCHEMA_VERSION!r}, got {schema_version!r}"
        )
    elif not schema_version and not may_autofill:
        errors.append(
            _field_prefix(case_id, source_kind, "schema_version") + ": required"
        )

    source = working.get("source")
    if not (isinstance(source, str) and source.strip()):
        errors.append(
            _field_prefix(case_id, source_kind, "source")
            + ": non-empty string required"
        )

    if working.get("is_realtime") is True:
        errors.append(
            _field_prefix(case_id, source_kind, "is_realtime")
            + ": must not be true"
        )

    timestamp = working.get("timestamp")
    if timestamp is None or (isinstance(timestamp, str) and not timestamp.strip()):
        if not allow_missing_timestamp:
            errors.append(
                _field_prefix(case_id, source_kind, "timestamp")
                + ": ISO-8601 timestamp required"
            )
    elif not isinstance(timestamp, str) or not ISO_TIMESTAMP_RE.match(timestamp.strip()):
        errors.append(
            _field_prefix(case_id, source_kind, "timestamp")
            + ": invalid ISO-8601 timestamp"
        )
    else:
        parsed = _parse_iso_timestamp(timestamp)
        if parsed is None:
            errors.append(
                _field_prefix(case_id, source_kind, "timestamp")
                + ": invalid ISO-8601 timestamp"
            )
        else:
            now = datetime.now(timezone.utc)
            # Allow small clock skew; reject clearly future "captured" states.
            if parsed > now.replace(microsecond=0) and (parsed - now).total_seconds() > 300:
                errors.append(
                    _field_prefix(case_id, source_kind, "timestamp")
                    + ": future timestamp is not allowed for captured site state"
                )

    for field in OBJECT_FIELDS:
        value = working.get(field)
        if value is None:
            errors.append(
                _field_prefix(case_id, source_kind, field) + ": object required"
            )
            continue
        if isinstance(value, list):
            errors.append(
                _field_prefix(case_id, source_kind, field)
                + ": must be an object, not an array"
            )
        elif not isinstance(value, dict):
            errors.append(
                _field_prefix(case_id, source_kind, field) + ": must be an object"
            )

    for path_error in _contains_non_finite(working, path=""):
        field = path_error.split(":", 1)[0].lstrip(".") or "root"
        errors.append(
            _field_prefix(case_id, source_kind, field)
            + ": NaN/Infinity are not allowed"
        )

    # Schema check after structural autofill candidates are applied.
    if schema_version == SCHEMA_VERSION or working.get("schema_version") == SCHEMA_VERSION:
        try:
            Draft202012Validator(_load_schema()).validate(working)
        except ValidationError as exc:
            location = ".".join(str(item) for item in exc.absolute_path) or "root"
            errors.append(
                _field_prefix(case_id, source_kind, location) + f": {exc.message}"
            )

    if errors:
        raise DynamicStateValidationError("; ".join(errors))
    return working
