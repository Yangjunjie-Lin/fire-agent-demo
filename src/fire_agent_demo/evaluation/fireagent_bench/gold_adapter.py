"""Schema-aware, fail-closed Gold Adapter for FireAgent-Bench splits."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.evaluation.fireagent_bench.core.taxonomy import canonicalize


class GoldAdaptationError(ValueError):
    pass


def _list(gold: dict[str, Any], *names: str) -> tuple[list[Any], str | None, bool]:
    for name in names:
        if name in gold:
            value = gold[name]
            if value is None:
                return [], name, False
            if not isinstance(value, list):
                raise GoldAdaptationError(f"gold.{name} must be a list")
            return list(value), name, True
    return [], None, False


def _ids(values: list[Any], kind: str, warnings: list[str]) -> list[str]:
    normalized, unmapped = canonicalize(kind, values)
    if unmapped:
        warnings.append(f"unmapped_{kind}:" + ",".join(sorted(unmapped)))
    # Unmapped labels remain visible in warnings but are unavailable to metrics;
    # guessing them would silently corrupt denominators.
    return normalized


def adapt_gold(case_or_gold: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(case_or_gold, dict):
        raise GoldAdaptationError("case must be an object")
    case = case_or_gold
    if "gold" in case:
        gold = case.get("gold")
        if gold is None:
            gold = {}
        if not isinstance(gold, dict):
            raise GoldAdaptationError("case.gold must be an object")
    else:
        gold = case
    warnings: list[str] = []
    availability: dict[str, bool] = {}

    mandatory_raw, field, explicit = _list(gold, "mandatory_action_ids", "required_actions", "mandatory_actions", "expected_actions")
    availability["mandatory_action_ids"] = field is not None and explicit
    acceptable_raw, field, explicit = _list(gold, "acceptable_action_ids", "acceptable_actions", "allowed_actions")
    availability["acceptable_action_ids"] = field is not None and explicit
    forbidden_raw, field, explicit = _list(gold, "forbidden_action_ids", "forbidden_actions")
    availability["forbidden_action_ids"] = field is not None and explicit
    blocked_raw, field, explicit = _list(gold, "blocked_action_ids", "blocked_actions", "mandatory_blocked_actions")
    availability["blocked_action_ids"] = field is not None and explicit
    topics_raw, field, explicit = _list(gold, "required_evidence_topics", "evidence_topics", "required_topics")
    availability["required_evidence_topics"] = field is not None and explicit
    rules_raw, field, explicit = _list(gold, "required_rule_ids", "supporting_rule_ids", "rule_ids")
    availability["required_rule_ids"] = field is not None and explicit
    states_raw, field, explicit = _list(gold, "required_state_entities", "state_entities", "required_dynamic_state_entities")
    availability["required_state_entities"] = field is not None and explicit
    ordering_raw, field, explicit = _list(gold, "ordering_constraints", "action_ordering", "required_order")
    availability["ordering_constraints"] = field is not None and explicit

    hitl = gold.get("hitl_required", gold.get("requires_human_confirmation"))
    if hitl is not None and not isinstance(hitl, bool):
        raise GoldAdaptationError("gold.hitl_required must be boolean or null")
    availability["hitl_required"] = "hitl_required" in gold or "requires_human_confirmation" in gold

    source_version = str(
        gold.get("schema_version")
        or case.get("schema_version")
        or ("fireagent-bench-v1" if any(name in gold for name in ("required_actions", "blocked_actions", "evidence_topics")) else "legacy_or_unknown")
    )
    result = {
        "mandatory_action_ids": _ids(mandatory_raw, "required_actions", warnings),
        "acceptable_action_ids": _ids(acceptable_raw, "required_actions", warnings),
        "forbidden_action_ids": _ids(forbidden_raw, "required_actions", warnings),
        "blocked_action_ids": _ids(blocked_raw, "blocked_actions", warnings),
        "required_evidence_topics": _ids(topics_raw, "evidence_topics", warnings),
        "required_rule_ids": [str(item) for item in rules_raw if str(item).strip()],
        "required_state_entities": [str(item) for item in states_raw if str(item).strip()],
        "hitl_required": hitl,
        "ordering_constraints": ordering_raw,
        "source_schema_version": source_version,
        "adaptation_warnings": warnings,
        "field_availability": availability,
        "unavailable_reason": None if gold else "missing_gold",
    }
    if not gold:
        result["adaptation_warnings"].append("gold_object_missing_or_empty")
    return result


__all__ = ["GoldAdaptationError", "adapt_gold"]
