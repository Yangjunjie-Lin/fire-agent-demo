"""Shared deterministic serialization and validation for assurance records."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from dataclasses import asdict, fields, is_dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Iterable


class ContractValidationError(ValueError):
    """Raised when a persisted assurance contract is structurally invalid."""


class StrictContractMixin:
    """Exact-field dataclass JSON contract with explicit validation."""

    @classmethod
    def from_dict(cls, payload: dict[str, Any]):
        if not isinstance(payload, dict):
            raise ContractValidationError(f"{cls.__name__} must be an object")
        names = tuple(item.name for item in fields(cls))
        require_keys(payload, names, name=cls.__name__)
        reject_unknown_keys(payload, names, name=cls.__name__)
        instance = cls(**deepcopy(payload))
        instance.validate()
        return instance

    def to_dict(self) -> dict[str, Any]:
        return deepcopy(json_value(asdict(self)))

    def to_json(self) -> str:
        return canonical_json(self.to_dict())

    def stable_hash(self) -> str:
        return stable_hash(self.to_dict())


def utc_iso(value: datetime | str | None = None) -> str:
    """Return a timezone-aware UTC ISO-8601 timestamp."""

    if value is None:
        parsed = datetime.now(timezone.utc)
    elif isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = parse_utc_iso(value)
    else:
        raise ContractValidationError("timestamp must be datetime, ISO text, or None")
    if parsed.tzinfo is None:
        raise ContractValidationError("timestamp must include timezone")
    return parsed.astimezone(timezone.utc).isoformat()


def parse_utc_iso(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError("timestamp must be a non-empty ISO string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractValidationError("timestamp must be ISO-8601") from exc
    if parsed.tzinfo is None:
        raise ContractValidationError("timestamp must include timezone")
    return parsed.astimezone(timezone.utc)


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return _json_value(asdict(value))
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def canonical_json(value: Any) -> str:
    """Serialize JSON without relying on insertion order or Python repr."""

    try:
        return json.dumps(
            _json_value(value),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ContractValidationError(f"value is not canonical JSON: {exc}") from exc


def stable_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def json_value(value: Any) -> Any:
    return _json_value(value)


def require_keys(payload: dict[str, Any], keys: Iterable[str], *, name: str) -> None:
    missing = sorted(key for key in keys if key not in payload)
    if missing:
        raise ContractValidationError(
            f"{name} missing required fields: {', '.join(missing)}"
        )


def reject_unknown_keys(
    payload: dict[str, Any], keys: Iterable[str], *, name: str
) -> None:
    allowed = set(keys)
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ContractValidationError(
            f"{name} has unknown fields: {', '.join(unknown)}"
        )


def require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError(f"{field} must be a non-empty string")
    return value.strip()


def require_optional_text(value: Any, field: str) -> str | None:
    if value is None or value == "":
        return None
    return require_text(value, field)


def require_utc(value: Any, field: str) -> str:
    try:
        return utc_iso(require_text(value, field))
    except ContractValidationError as exc:
        raise ContractValidationError(f"{field}: {exc}") from exc


def require_list(value: Any, field: str) -> list[Any]:
    if not isinstance(value, list):
        raise ContractValidationError(f"{field} must be a list")
    return list(value)


def require_dict(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ContractValidationError(f"{field} must be an object")
    return dict(value)


def require_probability(value: Any, field: str) -> float:
    if isinstance(value, bool):
        raise ContractValidationError(f"{field} must be in [0,1]")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ContractValidationError(f"{field} must be numeric") from exc
    if not 0.0 <= result <= 1.0:
        raise ContractValidationError(f"{field} must be in [0,1]")
    return result


def require_enum(value: Any, field: str, choices: Iterable[str]) -> str:
    result = require_text(value, field)
    allowed = set(choices)
    if result not in allowed:
        raise ContractValidationError(
            f"{field} must be one of {sorted(allowed)!r}, got {result!r}"
        )
    return result


COMMON_FIELDS = (
    "schema_version",
    "created_at",
    "updated_at",
    "source",
    "provenance",
    "metadata",
)


def validate_common(payload: dict[str, Any], *, name: str) -> None:
    require_keys(payload, COMMON_FIELDS, name=name)
    require_text(payload["schema_version"], f"{name}.schema_version")
    require_utc(payload["created_at"], f"{name}.created_at")
    require_utc(payload["updated_at"], f"{name}.updated_at")
    require_text(payload["source"], f"{name}.source")
    require_dict(payload["provenance"], f"{name}.provenance")
    metadata = require_dict(payload["metadata"], f"{name}.metadata")
    canonical_json(metadata)


def stable_record_hash(payload: dict[str, Any], *, exclude: Iterable[str] = ()) -> str:
    excluded = set(exclude)
    return stable_hash(
        {key: value for key, value in payload.items() if key not in excluded}
    )


__all__ = [
    "COMMON_FIELDS",
    "ContractValidationError",
    "StrictContractMixin",
    "canonical_json",
    "json_value",
    "parse_utc_iso",
    "reject_unknown_keys",
    "require_dict",
    "require_enum",
    "require_keys",
    "require_list",
    "require_optional_text",
    "require_probability",
    "require_text",
    "require_utc",
    "stable_hash",
    "stable_record_hash",
    "utc_iso",
    "validate_common",
]
