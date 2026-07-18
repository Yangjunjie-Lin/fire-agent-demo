from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from fire_agent_demo.shared.paths import PROJECT_ROOT


class ContractValidationError(ValueError):
    """Raised when a generated control-plane payload violates its contract."""


class ContractValidator:
    """Single entry point for all Resource Admin JSON Schema validation."""

    def __init__(self, repo_root: Path | str):
        self.repo_root = Path(repo_root).resolve()
        self.schema_root = self.repo_root / "schemas/resource_admin_v1"
        if not self.schema_root.is_dir():
            self.schema_root = PROJECT_ROOT / "schemas/resource_admin_v1"
        self._validators: dict[str, Draft202012Validator] = {}

    def validate(self, schema_name: str, payload: Any) -> None:
        validator = self._validator(schema_name)
        errors = sorted(validator.iter_errors(payload), key=lambda item: list(item.path))
        if not errors:
            return
        error = errors[0]
        location = ".".join(str(part) for part in error.absolute_path) or "<root>"
        raise ContractValidationError(
            f"{schema_name} contract validation failed at {location}: {error.message}"
        )

    def validate_many(self, schema_name: str, payloads: list[Any]) -> None:
        for index, payload in enumerate(payloads):
            try:
                self.validate(schema_name, payload)
            except ContractValidationError as exc:
                raise ContractValidationError(f"item {index}: {exc}") from exc

    def _validator(self, schema_name: str) -> Draft202012Validator:
        if schema_name not in self._validators:
            path = self.schema_root / schema_name
            if not path.is_file():
                raise FileNotFoundError(f"resource-admin schema not found: {path}")
            schema = json.loads(path.read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
            self._validators[schema_name] = Draft202012Validator(schema)
        return self._validators[schema_name]
