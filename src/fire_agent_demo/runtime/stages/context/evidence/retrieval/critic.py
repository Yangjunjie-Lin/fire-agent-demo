"""Deterministic evidence critic; never approves actions or creates facts."""

from __future__ import annotations

from typing import Any


def critique_evidence(
    evidence: list[dict[str, Any]],
    *,
    required_topics: list[str] | None = None,
    allowlisted_ids: set[str] | None = None,
) -> dict[str, Any]:
    allowlisted_ids = allowlisted_ids or {str(item.get("chunk_id") or item.get("id")) for item in evidence}
    valid = [item for item in evidence if str(item.get("chunk_id") or item.get("id")) in allowlisted_ids]
    topics = {str(topic) for item in valid for topic in item.get("topics", [])}
    missing = sorted(set(required_topics or []) - topics)
    contradiction_ids = [str(item.get("chunk_id") or item.get("id")) for item in valid if item.get("contradiction_status") in {"possible", "confirmed"}]
    confirmed = any(item.get("contradiction_status") == "confirmed" for item in valid)
    support = "unsupported" if not valid else ("partially_supported" if missing else "fully_supported")
    completeness = "insufficient" if not valid else ("partial" if missing else "complete")
    return {"retrieval_required": not valid or bool(missing), "evidence_relevance": "irrelevant" if not valid else ("partially_relevant" if missing else "relevant"), "support_level": support, "contradiction_status": "confirmed" if confirmed else ("possible" if contradiction_ids else "none"), "evidence_completeness": completeness, "additional_retrieval_required": not valid or bool(missing), "missing_topics": missing, "conflicting_evidence_ids": contradiction_ids, "critic_confidence": 1.0 if valid and not missing and not contradiction_ids else 0.5, "action_approval_allowed": False}
