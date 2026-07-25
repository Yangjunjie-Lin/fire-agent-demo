"""Machine-checkable CCCS v1 contract validation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from .enums import TheoremStatus


@dataclass(frozen=True, slots=True)
class ContractValidation:
    valid: bool
    errors: tuple[str, ...]
    theorem_targets: dict[str, str]


def repository_root() -> Path:
    return Path(__file__).resolve().parents[4]


def default_contract_path() -> Path:
    return repository_root() / "configs" / "research" / "a_cham_cccs_v1" / "research_contract.yaml"


def contract_schema_path() -> Path:
    return repository_root() / "schemas" / "research" / "a_cham_cccs_v1" / "research_contract.schema.json"


def load_contract(path: Path | None = None) -> dict[str, Any]:
    payload = yaml.safe_load((path or default_contract_path()).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("research contract root must be an object")
    return payload


def validate_contract(path: Path | None = None) -> ContractValidation:
    payload = load_contract(path)
    schema = json.loads(contract_schema_path().read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = [error.message for error in Draft202012Validator(schema).iter_errors(payload)]
    targets = payload.get("theorem_targets", {})
    if not isinstance(targets, dict):
        targets = {}
    statuses = {str(key): str(value) for key, value in targets.items()}
    allowed = {item.value for item in TheoremStatus}
    errors.extend(
        f"invalid theorem status for {key}: {value}"
        for key, value in statuses.items()
        if value not in allowed
    )
    if any(value in {"PROVED", "FORMALLY_VERIFIED", "THEOREM_CLOSED"} for value in statuses.values()):
        errors.append("testing cannot promote a theorem target to a proof status")
    if any(value != TheoremStatus.NOT_IMPLEMENTED.value for value in statuses.values()):
        errors.append("initial CCCS v1 theorem targets must remain NOT_IMPLEMENTED")
    return ContractValidation(
        valid=not errors,
        errors=tuple(sorted(set(errors))),
        theorem_targets=dict(sorted(statuses.items())),
    )


__all__ = [
    "ContractValidation",
    "contract_schema_path",
    "default_contract_path",
    "load_contract",
    "repository_root",
    "validate_contract",
]

