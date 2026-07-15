"""Strict syntactic and semantic validation for constrained model decisions."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_PATH = (
    REPO_ROOT / "schemas" / "agent_brain_v3" / "llm_agent_decision.schema.json"
)


class AgentDecisionValidationError(ValueError):
    """Raised when any part of a model decision exceeds its envelope."""


@dataclass(frozen=True, slots=True)
class ValidatedAgentDecision:
    payload: dict[str, Any]


def extract_exact_json_object(raw_text: str) -> dict[str, Any]:
    """Parse one exact JSON object; markdown fences and trailing text are invalid."""

    if not isinstance(raw_text, str) or not raw_text.strip():
        raise AgentDecisionValidationError("model output is empty")
    try:
        payload = json.loads(raw_text.strip())
    except json.JSONDecodeError as exc:
        raise AgentDecisionValidationError(
            f"model output is not exact JSON: {exc.msg}"
        ) from exc
    if not isinstance(payload, dict):
        raise AgentDecisionValidationError("model output must be a JSON object")
    return payload


def _schema_validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return Draft202012Validator(schema)


def _ids(items: Any, key: str) -> list[str]:
    if not isinstance(items, list):
        return []
    return [
        str(item.get(key))
        for item in items
        if isinstance(item, dict) and item.get(key)
    ]


def validate_agent_decision(
    payload: dict[str, Any],
    *,
    envelope: dict[str, Any],
) -> ValidatedAgentDecision:
    """Validate schema, allowlists, mandatory sets, and authority invariants."""

    errors = sorted(_schema_validator().iter_errors(payload), key=lambda e: list(e.path))
    if errors:
        first = errors[0]
        location = ".".join(str(item) for item in first.absolute_path) or "$"
        raise AgentDecisionValidationError(
            f"JSON Schema validation failed at {location}: {first.message}"
        )

    actions = payload["selected_actions"]
    selected_ids = _ids(actions, "action_id")
    if len(selected_ids) != len(set(selected_ids)):
        raise AgentDecisionValidationError("selected action IDs must be unique")
    catalog_ids = {
        str(item.get("action_id"))
        for item in envelope.get("action_catalog", [])
        if isinstance(item, dict) and item.get("action_id")
    }
    invented = sorted(set(selected_ids) - catalog_ids)
    if invented:
        raise AgentDecisionValidationError(
            "action allowlist violation: " + ", ".join(invented)
        )
    forbidden = set(str(item) for item in envelope.get("forbidden_action_ids", []))
    selected_forbidden = sorted(set(selected_ids).intersection(forbidden))
    if selected_forbidden:
        raise AgentDecisionValidationError(
            "forbidden action selected: " + ", ".join(selected_forbidden)
        )
    missing_mandatory = sorted(
        set(str(item) for item in envelope.get("mandatory_actions", []))
        - set(selected_ids)
    )
    if missing_mandatory:
        raise AgentDecisionValidationError(
            "mandatory action missing: " + ", ".join(missing_mandatory)
        )

    priorities = [item["priority"] for item in actions]
    if len(priorities) != len(set(priorities)):
        raise AgentDecisionValidationError("selected action priorities must be unique")

    allowed_rules = set(str(item) for item in envelope.get("allowed_rule_ids", []))
    allowed_evidence = set(
        str(item) for item in envelope.get("allowed_evidence_ids", [])
    )
    allowed_states = set(str(item) for item in envelope.get("allowed_state_ids", []))
    for item in actions:
        checks = (
            ("rule", item["supporting_rule_ids"], allowed_rules),
            (
                "evidence",
                item["supporting_evidence_chunk_ids"],
                allowed_evidence,
            ),
            ("state", item["supporting_state_ids"], allowed_states),
        )
        for label, values, allowed in checks:
            unknown = sorted(set(values) - allowed)
            if unknown:
                raise AgentDecisionValidationError(
                    f"{label} allowlist violation for {item['action_id']}: "
                    + ", ".join(unknown)
                )
        catalog_item = next(
            entry
            for entry in envelope["action_catalog"]
            if entry.get("action_id") == item["action_id"]
        )
        if catalog_item.get("requires_human_confirmation") is True and not item[
            "requires_human_confirmation"
        ]:
            raise AgentDecisionValidationError(
                f"confirmation requirement weakened for {item['action_id']}"
            )

    allowed_confirmations = set(
        str(item) for item in envelope.get("mandatory_confirmation_ids", [])
    )
    allowed_uncertainties = set(
        str(item) for item in envelope.get("allowed_uncertainty_types", [])
    )
    for uncertainty in payload["additional_uncertainties"]:
        if uncertainty["uncertainty_type"] not in allowed_uncertainties:
            raise AgentDecisionValidationError(
                "uncertainty type allowlist violation: "
                + uncertainty["uncertainty_type"]
            )
        confirmation_id = uncertainty["required_confirmation_id"]
        if confirmation_id not in allowed_confirmations:
            raise AgentDecisionValidationError(
                "confirmation allowlist violation: " + confirmation_id
            )

    return ValidatedAgentDecision(payload=payload)


def parse_and_validate_agent_decision(
    raw_text: str,
    *,
    envelope: dict[str, Any],
) -> ValidatedAgentDecision:
    return validate_agent_decision(
        extract_exact_json_object(raw_text),
        envelope=envelope,
    )


__all__ = [
    "AgentDecisionValidationError",
    "ValidatedAgentDecision",
    "extract_exact_json_object",
    "parse_and_validate_agent_decision",
    "validate_agent_decision",
]
