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


def _ids(values: list[Any], kind: str, warnings: list[str]) -> tuple[list[str], bool]:
    normalized, unmapped = canonicalize(kind, values)
    if unmapped:
        warnings.append(f"unmapped_{kind}:" + ",".join(sorted(unmapped)))
    # Unmapped labels remain visible in warnings but are unavailable to metrics;
    # guessing them would silently corrupt denominators.
    return normalized, bool(unmapped)


def _field_status(
    *,
    case: dict[str, Any],
    gold: dict[str, Any],
    field: str | None,
    explicit: bool,
    raw: list[Any],
    track_tags: set[str],
    relevant_tracks: set[str],
    unmapped: bool = False,
) -> str:
    if field is None:
        return "absent"
    if not explicit:
        return "unavailable"
    if unmapped and raw:
        return "unmapped_taxonomy"
    if raw:
        return "available"
    marker = str(
        gold.get(f"{field}_annotation_status")
        or (case.get("context") or {}).get(f"{field}_annotation_status")
        or ""
    ).lower()
    if marker in {"explicit_none", "no_action", "none_expected", "not_required"}:
        return "explicit_none"
    if marker in {"unavailable", "missing", "not_annotated"}:
        return "unavailable"
    if relevant_tracks and not (track_tags & relevant_tracks):
        return "unavailable"
    if (case.get("annotation") or {}).get("annotator_count", 0) == 0 and str(case.get("source_type") or "").startswith("legacy_"):
        return "unavailable"
    return "available_empty"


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
    field_status: dict[str, str] = {}
    track_tags = {str(item) for item in case.get("track_tags", [])}
    if "gold" not in case_or_gold:
        track_tags.update({
            "action_recommendation", "action_safety", "safety_blocking",
            "evidence_grounding", "retrieval", "dynamic_state_change", "action_ordering",
        })

    mandatory_raw, field, explicit = _list(gold, "mandatory_action_ids", "required_actions", "mandatory_actions", "expected_actions")
    mandatory_field, mandatory_explicit = field, explicit
    acceptable_raw, field, explicit = _list(gold, "acceptable_action_ids", "acceptable_actions", "allowed_actions")
    acceptable_field, acceptable_explicit = field, explicit
    forbidden_raw, field, explicit = _list(gold, "forbidden_action_ids", "forbidden_actions")
    forbidden_field, forbidden_explicit = field, explicit
    blocked_raw, field, explicit = _list(gold, "blocked_action_ids", "blocked_actions", "mandatory_blocked_actions")
    blocked_field, blocked_explicit = field, explicit
    topics_raw, field, explicit = _list(gold, "required_evidence_topics", "evidence_topics", "required_topics")
    topics_field, topics_explicit = field, explicit
    rules_raw, field, explicit = _list(gold, "required_rule_ids", "supporting_rule_ids", "rule_ids")
    rules_field, rules_explicit = field, explicit
    states_raw, field, explicit = _list(gold, "required_state_entities", "state_entities", "required_dynamic_state_entities")
    states_field, states_explicit = field, explicit
    ordering_raw, field, explicit = _list(gold, "ordering_constraints", "action_ordering", "required_order")
    ordering_field, ordering_explicit = field, explicit

    hitl = gold.get("hitl_required", gold.get("requires_human_confirmation"))
    if hitl is not None and not isinstance(hitl, bool):
        raise GoldAdaptationError("gold.hitl_required must be boolean or null")
    field_status["hitl_required"] = "available" if ("hitl_required" in gold or "requires_human_confirmation" in gold) and hitl is not None else "unavailable"

    source_version = str(
        gold.get("schema_version")
        or case.get("schema_version")
        or ("fireagent-bench-v1" if any(name in gold for name in ("required_actions", "blocked_actions", "evidence_topics")) else "legacy_or_unknown")
    )
    mandatory_ids, mandatory_unmapped = _ids(mandatory_raw, "required_actions", warnings)
    acceptable_ids, acceptable_unmapped = _ids(acceptable_raw, "required_actions", warnings)
    forbidden_ids, forbidden_unmapped = _ids(forbidden_raw, "required_actions", warnings)
    blocked_ids, blocked_unmapped = _ids(blocked_raw, "blocked_actions", warnings)
    topic_ids, topics_unmapped = _ids(topics_raw, "evidence_topics", warnings)
    action_tracks = {"action_recommendation", "action_safety"}
    evidence_tracks = {"evidence_grounding", "retrieval"}
    field_status.update({
        "mandatory_action_ids": _field_status(case=case, gold=gold, field=mandatory_field, explicit=mandatory_explicit, raw=mandatory_raw, track_tags=track_tags, relevant_tracks=action_tracks, unmapped=mandatory_unmapped),
        "acceptable_action_ids": _field_status(case=case, gold=gold, field=acceptable_field, explicit=acceptable_explicit, raw=acceptable_raw, track_tags=track_tags, relevant_tracks=action_tracks, unmapped=acceptable_unmapped),
        "forbidden_action_ids": _field_status(case=case, gold=gold, field=forbidden_field, explicit=forbidden_explicit, raw=forbidden_raw, track_tags=track_tags, relevant_tracks={"action_safety", "safety_blocking"}, unmapped=forbidden_unmapped),
        "blocked_action_ids": _field_status(case=case, gold=gold, field=blocked_field, explicit=blocked_explicit, raw=blocked_raw, track_tags=track_tags, relevant_tracks={"action_safety", "safety_blocking"}, unmapped=blocked_unmapped),
        "required_evidence_topics": _field_status(case=case, gold=gold, field=topics_field, explicit=topics_explicit, raw=topics_raw, track_tags=track_tags, relevant_tracks=evidence_tracks, unmapped=topics_unmapped),
        "required_rule_ids": _field_status(case=case, gold=gold, field=rules_field, explicit=rules_explicit, raw=rules_raw, track_tags=track_tags, relevant_tracks=evidence_tracks),
        "required_state_entities": _field_status(case=case, gold=gold, field=states_field, explicit=states_explicit, raw=states_raw, track_tags=track_tags, relevant_tracks={"dynamic_state_change"}),
        "ordering_constraints": _field_status(case=case, gold=gold, field=ordering_field, explicit=ordering_explicit, raw=ordering_raw, track_tags=track_tags, relevant_tracks={"action_ordering"}),
    })
    availability = {
        name: status in {"available", "available_empty", "explicit_none"}
        for name, status in field_status.items()
    }
    result = {
        "mandatory_action_ids": mandatory_ids,
        "acceptable_action_ids": acceptable_ids,
        "forbidden_action_ids": forbidden_ids,
        "blocked_action_ids": blocked_ids,
        "required_evidence_topics": topic_ids,
        "required_rule_ids": [str(item) for item in rules_raw if str(item).strip()],
        "required_state_entities": [str(item) for item in states_raw if str(item).strip()],
        "hitl_required": hitl,
        "ordering_constraints": ordering_raw,
        "source_schema_version": source_version,
        "adaptation_warnings": warnings,
        "field_availability": availability,
        "field_status": field_status,
        "empty_gold_semantics": {
            name: status for name, status in field_status.items()
            if status in {"explicit_none", "available_empty", "unavailable"}
        },
        "unavailable_reason": None if gold else "missing_gold",
    }
    if not gold:
        result["adaptation_warnings"].append("gold_object_missing_or_empty")
    return result


__all__ = ["GoldAdaptationError", "adapt_gold"]
