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


@dataclass(frozen=True, slots=True)
class EvidenceRegistryValidation:
    valid: bool
    errors: tuple[str, ...]
    statuses: dict[str, str]


def repository_root() -> Path:
    return Path(__file__).resolve().parents[4]


def default_contract_path() -> Path:
    return repository_root() / "configs" / "research" / "a_cham_cccs_v1" / "research_contract.yaml"


def contract_schema_path() -> Path:
    return repository_root() / "schemas" / "research" / "a_cham_cccs_v1" / "research_contract.schema.json"


def default_evidence_registry_path() -> Path:
    return (
        repository_root()
        / "configs"
        / "research"
        / "a_cham_cccs_v1"
        / "theorem_evidence_registry.yaml"
    )


def evidence_registry_schema_path() -> Path:
    return (
        repository_root()
        / "schemas"
        / "research"
        / "a_cham_cccs_v1"
        / "theorem_evidence_registry.schema.json"
    )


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


validate_frozen_research_contract = validate_contract


def load_theorem_evidence_registry(path: Path | None = None) -> dict[str, Any]:
    payload = yaml.safe_load(
        (path or default_evidence_registry_path()).read_text(encoding="utf-8")
    )
    if not isinstance(payload, dict):
        raise ValueError("theorem evidence registry root must be an object")
    return payload


def validate_theorem_evidence_registry(
    path: Path | None = None,
) -> EvidenceRegistryValidation:
    payload = load_theorem_evidence_registry(path)
    schema = json.loads(evidence_registry_schema_path().read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = [error.message for error in Draft202012Validator(schema).iter_errors(payload)]
    contract_targets = set(load_contract().get("theorem_targets", {}))
    entries = payload.get("entries", [])
    statuses: dict[str, str] = {}
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        target = str(entry.get("theorem_target", ""))
        status = str(entry.get("status", ""))
        if target in statuses:
            errors.append(f"duplicate evidence entry for {target}")
        statuses[target] = status
        if target not in contract_targets:
            errors.append(f"evidence target is absent from frozen contract: {target}")
        evidence_paths = (*entry.get("tests", []), *entry.get("artifacts", []))
        if status == TheoremStatus.EXHAUSTIVELY_CHECKED_BOUNDED.value:
            if not entry.get("evidence_scope"):
                errors.append(f"{target}: bounded evidence requires evidence_scope")
            if not entry.get("tests") or not entry.get("artifacts"):
                errors.append(f"{target}: bounded evidence requires tests and artifacts")
        if status == TheoremStatus.MANUALLY_PROVED.value and not entry.get("artifacts"):
            errors.append(f"{target}: manual proof requires a proof document")
        if status == TheoremStatus.MECHANISED_PROOF.value and not entry.get("artifacts"):
            errors.append(f"{target}: mechanised proof requires a proof assistant artifact")
        if status == TheoremStatus.MANUALLY_PROVED.value and entry.get("artifacts") and not any(
            Path(item).suffix.casefold() in {".md", ".pdf", ".docx"}
            for item in entry["artifacts"]
        ):
            errors.append(f"{target}: manual proof artifact must be a proof document")
        if status == TheoremStatus.MECHANISED_PROOF.value and entry.get("artifacts") and not any(
            Path(item).suffix.casefold() in {".lean", ".v", ".thy", ".agda"}
            for item in entry["artifacts"]
        ):
            errors.append(f"{target}: mechanised proof requires a proof assistant artifact")
        for relative_path in evidence_paths:
            if not (repository_root() / relative_path).is_file():
                errors.append(f"{target}: missing evidence file {relative_path}")
    if set(statuses) != contract_targets:
        errors.append("evidence registry targets must exactly match frozen contract targets")
    claim_path = (
        repository_root() / "configs" / "research" / "a_cham_cccs_v1" / "claim_matrix.yaml"
    )
    claims = yaml.safe_load(claim_path.read_text(encoding="utf-8"))
    for claim in claims if isinstance(claims, list) else []:
        target = str(claim.get("theorem_target", ""))
        claim_status = str(claim.get("current_status", ""))
        if statuses.get(target) != claim_status:
            errors.append(
                f"claim matrix conflict for {target}: {claim_status} != {statuses.get(target)}"
            )
    return EvidenceRegistryValidation(
        valid=not errors,
        errors=tuple(sorted(set(errors))),
        statuses=dict(sorted(statuses.items())),
    )


__all__ = [
    "ContractValidation",
    "EvidenceRegistryValidation",
    "contract_schema_path",
    "default_evidence_registry_path",
    "default_contract_path",
    "evidence_registry_schema_path",
    "load_contract",
    "load_theorem_evidence_registry",
    "repository_root",
    "validate_contract",
    "validate_frozen_research_contract",
    "validate_theorem_evidence_registry",
]
