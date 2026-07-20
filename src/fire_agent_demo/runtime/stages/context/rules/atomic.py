"""Atomic-rule schema helpers without rewriting legacy processed assets."""

from __future__ import annotations

from datetime import date
from typing import Any

ALLOWED_DEONTIC = frozenset({"must", "must_not", "should", "may", "advisory"})
ALLOWED_PRIORITY = frozenset({"low", "medium", "high", "critical"})
ALLOWED_REVIEW = frozenset({"candidate", "approved", "rejected"})


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _legacy_deontic(record: dict[str, Any]) -> str:
    rule_type = str(record.get("rule_type") or record.get("constraint_type") or "").lower()
    statement = str(record.get("rule_statement") or record.get("constraint") or record.get("text") or "")
    if rule_type in {"prohibition", "forbidden", "must_not"}:
        return "must_not"
    if rule_type in {"sop", "recommendation", "guidance", "advisory"}:
        return "advisory"
    if any(token in statement.lower() for token in ("should", "宜", "建议")):
        return "should"
    return "must"


def adapt_legacy_rule(
    record: dict[str, Any],
    *,
    source_chunk: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Adapt one legacy rule-like record; unknown authority remains unknown."""

    source_chunk = source_chunk or {}
    rule_id = str(
        record.get("rule_id")
        or record.get("constraint_id")
        or record.get("sop_template_id")
        or ""
    ).strip()
    source_id = str(record.get("source_id") or source_chunk.get("source_id") or "UNKNOWN_SOURCE")
    source_chunk_id = str(record.get("source_chunk_id") or source_chunk.get("chunk_id") or "")
    statement = str(
        record.get("action")
        or record.get("rule_statement")
        or record.get("constraint")
        or record.get("description")
        or record.get("text")
        or ""
    ).strip()
    source_type = str(source_chunk.get("source_type") or record.get("source_type") or "unknown")
    deontic = _legacy_deontic(record)
    if source_type in {"case", "accident", "historical_case"} and deontic != "must_not":
        deontic = "advisory"

    return {
        "schema_version": "atomic-rule-v2",
        "rule_id": rule_id,
        "source": {
            "document_id": str(record.get("document_id") or source_id),
            "source_id": source_id,
            "source_chunk_id": source_chunk_id,
            "authority": str(record.get("authority") or "unknown"),
            "authority_rank": int(record.get("authority_rank") or 0),
            "jurisdiction": str(record.get("jurisdiction") or "CN"),
            "document_version": str(record.get("document_version") or "unknown"),
            "effective_from": record.get("effective_from"),
            "effective_to": record.get("effective_to"),
            "article": record.get("article") or record.get("article_no"),
            "page_start": record.get("page_start", source_chunk.get("page_start")),
            "page_end": record.get("page_end", source_chunk.get("page_end")),
            "source_hash": str(
                record.get("source_hash")
                or source_chunk.get("content_sha256")
                or ""
            ),
            "document_type": source_type,
        },
        "scope": {
            "building_types": _list(record.get("building_types")),
            "incident_types": _list(record.get("incident_types")),
            "hazards": _list(record.get("hazards")),
            "equipment_types": _list(record.get("equipment_types")),
            "actor_types": _list(record.get("actor_types")),
        },
        "condition": record.get("condition") if isinstance(record.get("condition"), dict) else {"all": [], "any": [], "not": []},
        "deontic_type": deontic,
        "action": statement,
        "source_quote": str(record.get("evidence_quote") or source_chunk.get("text") or statement),
        "prohibited_actions": _list(record.get("prohibited_actions")),
        "exceptions": _list(record.get("exceptions")),
        "preconditions": _list(record.get("preconditions")),
        "postconditions": _list(record.get("postconditions")),
        "priority": str(record.get("priority") or "medium").lower(),
        "requires_human_confirmation": bool(record.get("requires_human_confirmation", False)),
        "supersedes": _list(record.get("supersedes")),
        "conflicts_with": _list(record.get("conflicts_with")),
        "exception_to": _list(record.get("exception_to")),
        "derived_from": _list(record.get("derived_from")) or ([source_chunk_id] if source_chunk_id else []),
        "review_status": str(record.get("review_status") or "candidate").lower(),
        "review_metadata": record.get("review_metadata") if isinstance(record.get("review_metadata"), dict) else {},
        "compatibility": {"legacy_adapter": True, "atomicity_verified": False},
    }


def _valid_date(value: Any) -> bool:
    if value is None:
        return True
    try:
        date.fromisoformat(str(value))
        return True
    except ValueError:
        return False


def validate_atomic_rule(rule: dict[str, Any], *, formal: bool = False) -> list[str]:
    errors: list[str] = []
    if rule.get("schema_version") != "atomic-rule-v2":
        errors.append("unsupported schema_version")
    if not str(rule.get("rule_id") or "").startswith("RULE_"):
        errors.append("rule_id must start with RULE_")
    source = rule.get("source") if isinstance(rule.get("source"), dict) else {}
    for key in ("document_id", "source_id", "source_chunk_id", "authority", "jurisdiction", "document_version", "source_hash"):
        if not str(source.get(key) or "").strip():
            errors.append(f"source.{key} is required")
    if source.get("page_start") is None or source.get("page_end") is None:
        errors.append("source page metadata is required")
    if not _valid_date(source.get("effective_from")) or not _valid_date(source.get("effective_to")):
        errors.append("effective period must use ISO dates")
    if rule.get("deontic_type") not in ALLOWED_DEONTIC:
        errors.append("invalid deontic_type")
    if rule.get("priority") not in ALLOWED_PRIORITY:
        errors.append("invalid priority")
    if rule.get("review_status") not in ALLOWED_REVIEW:
        errors.append("invalid review_status")
    if not str(rule.get("action") or "").strip():
        errors.append("action is required")
    if not str(rule.get("source_quote") or "").strip():
        errors.append("source_quote is required")
    if formal and rule.get("review_status") != "approved":
        errors.append("formal rules must be approved")
    if formal and source.get("effective_from") is None:
        errors.append("formal rules require effective_from")
    if source.get("document_type") in {"case", "accident", "historical_case"} and rule.get("deontic_type") in {"must", "must_not"}:
        errors.append("accident evidence cannot receive statutory authority automatically")
    return errors
