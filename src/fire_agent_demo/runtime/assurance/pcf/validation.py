"""JSON Schema and Python cross-reference validation entry points."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from .canonical import ProofCommitmentFrontier
from .commitments import ProofCommitment
from .history import FullCertificationHistory


def repository_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    raise RuntimeError("repository root not found")


def schema_path(name: str) -> Path:
    return repository_root() / "schemas" / "research" / "a_cham_v13" / name


def validate_against_schema(payload: dict[str, Any], name: str) -> None:
    import json

    schema = json.loads(schema_path(name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    schema_directory = schema_path(name).parent
    resources = []
    for candidate in schema_directory.glob("*.schema.json"):
        document = json.loads(candidate.read_text(encoding="utf-8"))
        if "$id" in document:
            resources.append((document["$id"], Resource.from_contents(document)))
    registry = Registry().with_resources(resources)
    validator = Draft202012Validator(
        schema, registry=registry, format_checker=FormatChecker()
    )
    errors = sorted(validator.iter_errors(payload), key=lambda item: list(item.path))
    if errors:
        details = "; ".join(
            f"{'/'.join(str(item) for item in error.path) or '<root>'}: {error.message}"
            for error in errors
        )
        raise ValueError(details)


def validate_history(history: FullCertificationHistory) -> None:
    validate_against_schema(
        history.to_dict(), "full_certification_history_v1.schema.json"
    )


def validate_commitment(commitment: ProofCommitment) -> None:
    validate_against_schema(commitment.to_dict(), "proof_commitment_v1.schema.json")


def validate_frontier(frontier: ProofCommitmentFrontier) -> None:
    validate_against_schema(
        frontier.to_dict(), "proof_commitment_frontier_v1.schema.json"
    )


__all__ = [
    "repository_root", "schema_path", "validate_against_schema", "validate_commitment",
    "validate_frontier", "validate_history",
]
