from fire_agent_demo.runtime.stages.context.rules import (
    adapt_legacy_rule,
    evaluate_rule_applicability,
    resolve_rule_conflict,
    validate_atomic_rule,
)


def atomic(**overrides):
    value = adapt_legacy_rule(
        {"rule_id": "RULE_TEST", "rule_statement": "isolate power", "source_id": "SRC", "source_chunk_id": "CHK", "page_start": 1, "page_end": 1, "review_status": "approved", "effective_from": "2020-01-01"},
        source_chunk={"chunk_id": "CHK", "source_id": "SRC", "source_type": "regulation", "page_start": 1, "page_end": 1, "content_sha256": "abc", "text": "isolate power"},
    )
    for key, item in overrides.items():
        value[key] = item
    return value


def test_legacy_adapter_preserves_quote_and_provenance():
    rule = atomic()
    assert rule["source_quote"] == "isolate power"
    assert rule["source"]["source_hash"] == "abc"
    assert validate_atomic_rule(rule) == []


def test_formal_missing_effective_date_fails():
    rule = atomic()
    rule["source"]["effective_from"] = None
    assert "formal rules require effective_from" in validate_atomic_rule(rule, formal=True)


def test_accident_recommendation_is_advisory():
    rule = adapt_legacy_rule({"rule_id": "RULE_CASE", "rule_type": "recommendation", "rule_statement": "improve training", "source_chunk_id": "CHK"}, source_chunk={"chunk_id": "CHK", "source_type": "case"})
    assert rule["deontic_type"] == "advisory"


def test_applicability_scope_match_and_expiry():
    rule = atomic()
    rule["scope"]["building_types"] = ["mall"]
    assert evaluate_rule_applicability(rule, {"building_type": "mall"}, at_date="2026-01-01")["status"] == "applicable"
    rule["source"]["effective_to"] = "2021-01-01"
    assert evaluate_rule_applicability(rule, {"building_type": "mall"}, at_date="2026-01-01")["status"] == "not_applicable"


def test_missing_incident_scope_is_unknown():
    rule = atomic()
    rule["scope"]["hazards"] = ["electrical"]
    result = evaluate_rule_applicability(rule, {}, at_date="2026-01-01")
    assert result["status"] == "unknown"


def test_explicit_exception_wins_conflict():
    left, right = atomic(), atomic()
    left["rule_id"], right["rule_id"] = "RULE_LEFT", "RULE_RIGHT"
    left["deontic_type"], right["deontic_type"] = "must", "must_not"
    left["exception_to"] = ["RULE_RIGHT"]
    result = resolve_rule_conflict(left, right)
    assert result["selected_rule_id"] == "RULE_LEFT"


def test_unresolved_tie_requires_hitl():
    left, right = atomic(), atomic()
    left["rule_id"], right["rule_id"] = "RULE_LEFT", "RULE_RIGHT"
    left["deontic_type"], right["deontic_type"] = "must", "must_not"
    result = resolve_rule_conflict(left, right)
    assert result["resolution_status"] == "unresolved"
    assert result["requires_human_confirmation"] is True
