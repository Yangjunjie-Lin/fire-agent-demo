"""Machine-checkable A-CHAM v13 research contract validation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from .validation import repository_root


EXPECTED_OBJECT = {"name": "Proof-Commitment Frontier", "abbreviation": "PCF"}
EXPECTED_SOURCE = {"name": "ACTAH Full Certification History"}
EXPECTED_TARGET = {"name": "Proof-Commitment Frontier"}
REQUIRED_ASSUMPTIONS = frozenset(
    {
        "fully_observable_certification_updates",
        "atomic_release_dispatch_boundary",
        "finite_continuation_episode",
        "typed_proof_fields",
        "deterministic_canonicalization",
    }
)
REQUIRED_KILL_CRITERIA = frozenset(
    {
        "generic_myhill_nerode_restatement", "frontier_overapproximation",
        "impact_incompleteness", "snapshot_separation_failure",
        "audit_decision_conflation", "artificial_commitment_bits", "no_succinctness",
        "marp_rebranding", "encoding_dependence", "no_width_result",
    }
)


@dataclass(frozen=True, slots=True)
class ResearchContractValidation:
    valid: bool
    errors: tuple[str, ...]
    theorem_statuses: dict[str, str]


def default_contract_path() -> Path:
    return repository_root() / "configs" / "research" / "a_cham_v13" / "research_contract_v13.yaml"


def contract_schema_path() -> Path:
    return repository_root() / "schemas" / "research" / "a_cham_v13" / "research_contract_v13.schema.json"


def load_research_contract(path: Path | None = None) -> dict[str, Any]:
    payload = yaml.safe_load((path or default_contract_path()).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("research contract root must be an object")
    return payload


def validate_research_contract(path: Path | None = None) -> ResearchContractValidation:
    payload = load_research_contract(path)
    schema = json.loads(contract_schema_path().read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = [error.message for error in Draft202012Validator(schema).iter_errors(payload)]
    theorem_targets = payload.get("theorem_targets", {})
    statuses = {
        str(name): str(record.get("status"))
        for name, record in theorem_targets.items()
        if isinstance(record, dict)
    } if isinstance(theorem_targets, dict) else {}
    if any(status == "PROVED" for status in statuses.values()):
        errors.append("unproved theorem target must not be marked PROVED")
    if payload.get("research_object") != EXPECTED_OBJECT:
        errors.append("central research object drifted from Proof-Commitment Frontier")
    if payload.get("source_semantics") != EXPECTED_SOURCE:
        errors.append("source semantics drifted from ACTAH Full Certification History")
    if payload.get("target_abstraction") != EXPECTED_TARGET:
        errors.append("target abstraction drifted from Proof-Commitment Frontier")
    assumptions = set(payload.get("frozen_assumptions", ()))
    missing_assumptions = REQUIRED_ASSUMPTIONS - assumptions
    if missing_assumptions:
        errors.append(f"missing frozen assumptions: {sorted(missing_assumptions)}")
    criteria = set(payload.get("kill_criteria", ()))
    missing_criteria = REQUIRED_KILL_CRITERIA - criteria
    if missing_criteria:
        errors.append(f"missing kill criteria: {sorted(missing_criteria)}")
    return ResearchContractValidation(
        valid=not errors,
        errors=tuple(sorted(set(errors))),
        theorem_statuses=dict(sorted(statuses.items())),
    )


__all__ = [
    "ResearchContractValidation", "contract_schema_path", "default_contract_path",
    "load_research_contract", "validate_research_contract",
]
