"""Offline deterministic entailment boundary for action proof."""

from __future__ import annotations

import re
from typing import Any, Protocol


STATUSES = frozenset({"supports", "contradicts", "mentions", "unknown"})
GENERIC_TERMS = frozenset({
    "fire", "smoke", "safety", "incident", "emergency", "risk", "action",
    "evidence", "support", "火灾", "火", "烟", "安全", "应急", "风险",
})


def tokens(value: Any) -> set[str]:
    if isinstance(value, dict):
        value = " ".join(str(item) for item in value.values() if item not in (None, "", [], {}))
    elif isinstance(value, (list, tuple, set)):
        value = " ".join(str(item) for item in value)
    return {item for item in re.findall(r"[a-z][a-z0-9_]+|[\u4e00-\u9fff]{2,}", str(value).lower()) if len(item) > 1}


def _strings(value: Any) -> set[str]:
    if isinstance(value, dict):
        values = []
        for key, item in value.items():
            if key in {"required_actions", "actions", "action_ids", "supports", "contradicts"}:
                values.extend(item if isinstance(item, list) else [item])
        return {str(item) for item in values if item not in (None, "")}
    if isinstance(value, list):
        return {str(item) for item in value}
    return {str(value)} if value not in (None, "") else set()


class EntailmentProvider(Protocol):
    provider: str

    def evaluate(self, action: dict[str, Any], record: dict[str, Any], *, support_kind: str) -> dict[str, Any]: ...


class DisabledEntailmentProvider:
    provider = "disabled"

    def evaluate(self, action: dict[str, Any], record: dict[str, Any], *, support_kind: str) -> dict[str, Any]:
        return {"entailment_status": "unknown", "entailment_confidence": 0.0, "provider": self.provider, "reason": "provider_disabled"}


class DeterministicEntailmentProvider:
    provider = "deterministic"

    def evaluate(self, action: dict[str, Any], record: dict[str, Any], *, support_kind: str) -> dict[str, Any]:
        action_id = str(action.get("action_id") or action.get("id") or "")
        explicit_supports = _strings(record.get("supports")) | _strings(record.get("supported_action_ids"))
        explicit_contradicts = _strings(record.get("contradicts")) | _strings(record.get("contradicted_action_ids"))
        stance = str(record.get("stance") or record.get("entailment_status") or record.get("relation_type") or "").lower()
        relation = str(record.get("relation") or "").lower()
        target = str(record.get("target_action_id") or record.get("object") or "")
        if action_id in explicit_contradicts or stance in {"contradicts", "refutes"} or (relation in {"contradicts", "violates", "blocks"} and target == action_id):
            return {"entailment_status": "contradicts", "entailment_confidence": 1.0, "provider": self.provider, "reason": "explicit_contradiction"}
        if action_id in explicit_supports or (relation in {"supports", "requires", "satisfies", "governed_by", "applicable_to"} and target == action_id):
            return {"entailment_status": "supports", "entailment_confidence": 1.0, "provider": self.provider, "reason": "explicit_typed_relation"}

        action_topics = {str(item).lower() for item in action.get("required_evidence_topics", action.get("evidence_topics", []))}
        record_topics = {str(item).lower() for item in record.get("topics", [])}
        exact_topics = action_topics & record_topics
        action_claim = str(action.get("required_claim") or action.get("claim") or "")
        record_claim = str(record.get("claim") or record.get("evidence_claim") or record.get("rule_statement") or "")
        claim_terms = tokens(action_claim) - GENERIC_TERMS
        record_claim_terms = tokens(record_claim) - GENERIC_TERMS
        claim_alignment = len(claim_terms & record_claim_terms) / max(len(claim_terms), 1) if claim_terms and record_claim_terms else 0.0

        if support_kind == "rule":
            atomic = record.get("atomic_rule") if isinstance(record.get("atomic_rule"), dict) else {}
            modality = str(atomic.get("modality") or record.get("modality") or "").lower()
            rule_actions = _strings(atomic.get("supports")) | _strings(atomic.get("required_actions"))
            if action_id in rule_actions and modality not in {"prohibition", "forbidden"}:
                return {"entailment_status": "supports", "entailment_confidence": 0.95, "provider": self.provider, "reason": "rule_obligation"}
            if action_id in rule_actions and modality in {"prohibition", "forbidden"}:
                return {"entailment_status": "contradicts", "entailment_confidence": 0.95, "provider": self.provider, "reason": "rule_prohibition"}

        if support_kind == "state":
            entity = str(record.get("entity_id") or "")
            preconditions = action.get("preconditions", [])
            for precondition in preconditions:
                if not isinstance(precondition, dict):
                    continue
                target_entity = str(precondition.get("entity_id") or precondition.get("state_id") or precondition.get("id") or "")
                expected = precondition.get("expected_status") or precondition.get("status")
                if target_entity and target_entity == entity:
                    if expected is not None and str(record.get("status")) != str(expected):
                        return {"entailment_status": "contradicts", "entailment_confidence": 0.9, "provider": self.provider, "reason": "state_precondition_mismatch"}
                    return {"entailment_status": "supports", "entailment_confidence": 0.9, "provider": self.provider, "reason": "state_precondition_satisfied"}

        if exact_topics and (claim_alignment >= 0.5 or not claim_terms):
            return {"entailment_status": "supports", "entailment_confidence": round(max(0.6, claim_alignment), 6), "provider": self.provider, "reason": "topic_and_claim_alignment"}

        action_terms = tokens({
            "action": action_id, "title": action.get("title"), "description": action.get("description"),
            "claim": action_claim, "topics": list(action_topics),
        })
        record_terms = tokens({
            "title": record.get("title"), "text": record.get("text"), "claim": record_claim,
            "topics": list(record_topics), "subject": record.get("subject"), "object": record.get("object"),
        })
        meaningful_overlap = (action_terms & record_terms) - GENERIC_TERMS
        if meaningful_overlap or ((action_terms & record_terms) & GENERIC_TERMS):
            return {"entailment_status": "mentions", "entailment_confidence": 0.25 if meaningful_overlap else 0.1, "provider": self.provider, "reason": "lexical_mention_only"}
        return {"entailment_status": "unknown", "entailment_confidence": 0.0, "provider": self.provider, "reason": "no_semantic_relation"}


class MockEntailmentProvider(DeterministicEntailmentProvider):
    provider = "mock"


class LocalEntailmentProvider:
    provider = "local"

    def __init__(self, evaluate_fn: Any) -> None:
        self.evaluate_fn = evaluate_fn

    def evaluate(self, action: dict[str, Any], record: dict[str, Any], *, support_kind: str) -> dict[str, Any]:
        result = dict(self.evaluate_fn(action, record, support_kind=support_kind))
        status = str(result.get("entailment_status") or "unknown")
        if status not in STATUSES:
            raise ValueError("invalid local entailment status")
        return {**result, "provider": self.provider}


class APIEntailmentProvider(LocalEntailmentProvider):
    provider = "api_optional"


__all__ = [
    "APIEntailmentProvider", "DeterministicEntailmentProvider", "DisabledEntailmentProvider",
    "EntailmentProvider", "LocalEntailmentProvider", "MockEntailmentProvider", "STATUSES", "tokens",
]
