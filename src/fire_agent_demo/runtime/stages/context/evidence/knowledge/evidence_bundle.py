from __future__ import annotations

import hashlib
from typing import Any

from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import stringify_value, trim_text
from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_trace import find_relevant_graph_traces
from fire_agent_demo.runtime.stages.context.evidence.knowledge.rule_matcher import build_match_terms


PROHIBIT_TERMS = (
    "不得",
    "禁止",
    "严禁",
    "不应",
    "不得占用",
    "不得堵塞",
    "不得封闭",
    "do not",
    "must not",
    "prohibited",
    "forbidden",
    "blocked",
)

SUPPORT_TERMS = (
    "应",
    "需要",
    "保持",
    "确认",
    "检查",
    "准备",
    "疏散",
    "救援",
    "requires",
    "should",
    "must",
    "confirm",
    "check",
    "prepare",
    "maintain",
)

ACTION_KEYWORD_HINTS = {
    "route": [
        "route",
        "evacuation",
        "blocked",
        "通道",
        "疏散通道",
        "安全出口",
        "堵塞",
        "封闭",
    ],
    "electrical": [
        "electrical",
        "power",
        "water",
        "电气",
        "电气火灾",
        "断电",
        "切断电源",
        "水",
    ],
    "smoke": [
        "smoke",
        "respiratory",
        "浓烟",
        "烟气",
        "排烟",
        "呼吸防护",
    ],
    "rescue": [
        "rescue",
        "trapped",
        "medical",
        "搜救",
        "救援",
        "被困",
        "医疗",
    ],
    "stale": [
        "stale",
        "refresh",
        "uncertainty",
        "过期",
        "陈旧",
        "刷新",
        "人工确认",
        "不确定",
    ],
}


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def safe_text(value: Any) -> str:
    return stringify_value(value)


def get_action_id(action: dict[str, Any], action_group: str, index: int) -> str:
    for key in ("action_id", "blocked_action_id", "confirmation_id", "id"):
        value = action.get(key)

        if isinstance(value, str) and value.strip():
            return value.strip()

    return f"{action_group.upper()}_{index:04d}"


def action_claim(action: dict[str, Any]) -> str:
    parts: list[str] = []

    for key in ("title", "description", "reason", "question", "rationale"):
        text = safe_text(action.get(key))
        if text:
            parts.append(text)

    return " ".join(parts).strip()


def action_search_text(action: dict[str, Any]) -> str:
    parts: list[str] = []

    for key in (
        "action_id",
        "blocked_action_id",
        "confirmation_id",
        "action_type",
        "priority",
        "title",
        "description",
        "reason",
        "question",
        "rationale",
    ):
        text = safe_text(action.get(key))
        if text:
            parts.append(text)

    for target in as_list(action.get("targets")):
        text = safe_text(target)
        if text:
            parts.append(text)

    return " ".join(parts).lower()


def infer_action_terms(
    action: dict[str, Any],
    structured_incident: dict[str, Any] | None = None,
) -> list[str]:
    terms: list[str] = []

    if structured_incident:
        terms.extend(build_match_terms(structured_incident))

    action_text = action_search_text(action)

    for keyword, hints in ACTION_KEYWORD_HINTS.items():
        if keyword in action_text or any(hint.lower() in action_text for hint in hints):
            terms.extend(hints)

    for token in action_text.replace("_", " ").split():
        if len(token) >= 4:
            terms.append(token)

    return sorted(set(term for term in terms if term))


def collect_agent_actions(
    agent_brain: dict[str, Any],
) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []

    groups = (
        ("candidate_action", "candidate_actions"),
        ("blocked_action", "blocked_actions"),
        ("missing_confirmation", "missing_confirmations"),
    )

    for action_group, key in groups:
        for index, item in enumerate(as_list(agent_brain.get(key)), start=1):
            if not isinstance(item, dict):
                continue

            action = dict(item)
            action["action_group"] = action_group
            action["normalized_action_id"] = get_action_id(
                action,
                action_group,
                index,
            )
            actions.append(action)

    return actions


def source_chunk_id(item: dict[str, Any]) -> str | None:
    for key in ("chunk_id", "source_chunk_id", "evidence_chunk_id", "evidence_id"):
        value = item.get(key)

        if isinstance(value, str) and value.strip():
            return value.strip()

    return None


def normalize_source_chunk(item: dict[str, Any]) -> dict[str, Any]:
    chunk_id = source_chunk_id(item)

    return {
        "chunk_id": chunk_id,
        "source_id": item.get("source_id"),
        "title": item.get("title"),
        "source_type": item.get("source_type"),
        "page_start": item.get("page_start"),
        "page_end": item.get("page_end"),
        "score": item.get("score"),
        "matched_terms": item.get("matched_terms", []),
        "text": trim_text(safe_text(item.get("text")), max_chars=260),
    }


def normalize_rule(item: dict[str, Any]) -> dict[str, Any]:
    rule_id = item.get("id") or item.get("rule_id") or item.get("constraint_id")

    return {
        "id": rule_id,
        "kind": item.get("kind"),
        "priority": item.get("priority"),
        "rule_type": item.get("rule_type"),
        "source_id": item.get("source_id"),
        "source_chunk_id": item.get("source_chunk_id"),
        "matched_terms": item.get("matched_terms", []),
        "text": trim_text(safe_text(item.get("text")), max_chars=260),
    }


def text_matches_terms(text: str, terms: list[str]) -> bool:
    lowered = text.lower()

    return any(
        str(term).lower() in lowered
        for term in terms
        if str(term).strip()
    )


def bind_source_chunks(
    action: dict[str, Any],
    evidence_results: dict[str, Any],
    terms: list[str],
    *,
    limit: int = 5,
) -> list[dict[str, Any]]:
    explicit_chunk_ids = {
        str(chunk_id)
        for chunk_id in as_list(action.get("supporting_evidence_chunk_ids"))
        if chunk_id
    }

    chunks: list[dict[str, Any]] = []
    seen: set[str] = set()

    for item in as_list(evidence_results.get("matches")):
        if not isinstance(item, dict):
            continue

        chunk_id = source_chunk_id(item)

        if not chunk_id:
            continue

        text = " ".join(
            [
                safe_text(item.get("text")),
                safe_text(item.get("title")),
                " ".join(str(term) for term in as_list(item.get("matched_terms"))),
            ]
        )

        is_explicit = chunk_id in explicit_chunk_ids
        is_relevant = text_matches_terms(text, terms)

        if not is_explicit and not is_relevant:
            continue

        if chunk_id in seen:
            continue

        seen.add(chunk_id)
        chunks.append(normalize_source_chunk(item))

        if len(chunks) >= limit:
            break

    return chunks


def bind_rules(
    action: dict[str, Any],
    rule_matches: dict[str, Any],
    terms: list[str],
    *,
    limit: int = 5,
) -> list[dict[str, Any]]:
    explicit_rule_ids = {
        str(rule_id)
        for rule_id in as_list(action.get("supporting_rule_ids"))
        if rule_id
    }

    rules: list[dict[str, Any]] = []
    seen: set[str] = set()

    for item in as_list(rule_matches.get("matches")):
        if not isinstance(item, dict):
            continue

        rule = normalize_rule(item)
        rule_id = safe_text(rule.get("id"))

        if not rule_id:
            continue

        text = " ".join(
            [
                safe_text(rule.get("text")),
                safe_text(rule.get("rule_type")),
                " ".join(str(term) for term in as_list(rule.get("matched_terms"))),
            ]
        )

        is_explicit = rule_id in explicit_rule_ids
        is_relevant = text_matches_terms(text, terms)

        if not is_explicit and not is_relevant:
            continue

        if rule_id in seen:
            continue

        seen.add(rule_id)
        rules.append(rule)

        if len(rules) >= limit:
            break

    return rules


def support_level_for(
    source_chunks: list[dict[str, Any]],
    matched_rules: list[dict[str, Any]],
    graph_traces: list[dict[str, Any]],
) -> str:
    evidence_type_count = sum(
        bool(items)
        for items in (source_chunks, matched_rules, graph_traces)
    )

    if evidence_type_count >= 3:
        return "strong"

    if evidence_type_count == 2:
        return "medium"

    if evidence_type_count == 1:
        return "weak"

    return "missing"


def citation_coverage_for(
    source_chunks: list[dict[str, Any]],
    matched_rules: list[dict[str, Any]],
    graph_traces: list[dict[str, Any]],
) -> dict[str, Any]:
    covered_types = {
        "source_chunks": bool(source_chunks),
        "matched_rules": bool(matched_rules),
        "graph_traces": bool(graph_traces),
    }
    covered_count = sum(covered_types.values())

    return {
        **covered_types,
        "covered_evidence_type_count": covered_count,
        "required_evidence_type_count": 3,
        "coverage_score": round(covered_count / 3, 3),
    }


def classify_rule_polarity(rule: dict[str, Any]) -> str:
    text = safe_text(rule.get("text")).lower()

    if any(term.lower() in text for term in PROHIBIT_TERMS):
        return "prohibit"

    if any(term.lower() in text for term in SUPPORT_TERMS):
        return "support"

    return "neutral"


def clean_conflict_term(term: Any) -> str:
    text = safe_text(term).strip().lower()

    if len(text) < 2:
        return ""

    generic_terms = {
        "and",
        "the",
        "for",
        "with",
        "must",
        "should",
        "shall",
        "need",
        "needs",
        "requires",
        "required",
        "confirm",
        "check",
        "prepare",
        "maintain",
        "do not",
        "must not",
        "prohibited",
        "forbidden",
    }

    if text in generic_terms:
        return ""

    return text


def rule_context_terms(
    rule: dict[str, Any],
    action_terms: list[str],
) -> set[str]:
    text = " ".join(
        [
            safe_text(rule.get("text")),
            safe_text(rule.get("rule_type")),
            safe_text(rule.get("source_chunk_id")),
        ]
    ).lower()

    terms: set[str] = set()

    for term in as_list(rule.get("matched_terms")):
        clean_term = clean_conflict_term(term)
        if clean_term:
            terms.add(clean_term)

    for term in action_terms:
        clean_term = clean_conflict_term(term)
        if clean_term and clean_term in text:
            terms.add(clean_term)

    return terms


def detect_conflicting_rules(
    matched_rules: list[dict[str, Any]],
    terms: list[str],
) -> list[dict[str, Any]]:
    support_rules: list[dict[str, Any]] = []
    prohibit_rules: list[dict[str, Any]] = []

    for rule in matched_rules:
        polarity = classify_rule_polarity(rule)

        if polarity == "support":
            support_rules.append(rule)

        elif polarity == "prohibit":
            prohibit_rules.append(rule)

    if not support_rules or not prohibit_rules:
        return []

    overlap_terms: set[str] = set()

    for support_rule in support_rules:
        support_terms = rule_context_terms(support_rule, terms)

        if not support_terms:
            continue

        for prohibit_rule in prohibit_rules:
            prohibit_terms = rule_context_terms(prohibit_rule, terms)
            overlap_terms.update(support_terms & prohibit_terms)

    if not overlap_terms:
        return []

    return [
        {
            "conflict_type": "support_and_prohibit_rules_for_same_action_context",
            "subject_terms": sorted(overlap_terms)[:8],
            "support_rule_ids": [
                rule.get("id")
                for rule in support_rules
                if rule.get("id")
            ],
            "prohibit_rule_ids": [
                rule.get("id")
                for rule in prohibit_rules
                if rule.get("id")
            ],
            "requires_human_review": True,
        }
    ]


def evidence_status_for(
    support_level: str,
    conflicts: list[dict[str, Any]],
) -> str:
    if conflicts:
        return "conflicting"

    if support_level == "missing":
        return "missing"

    if support_level == "weak":
        return "partially_supported"

    return "supported"


def stable_bundle_id(
    action_id: str,
    claim: str,
) -> str:
    digest = hashlib.sha1(
        f"{action_id}|{claim}".encode("utf-8")
    ).hexdigest()[:12].upper()

    return f"BUNDLE_{digest}"


def build_evidence_bundle_for_action(
    action: dict[str, Any],
    *,
    structured_incident: dict[str, Any] | None,
    rule_matches: dict[str, Any],
    evidence_results: dict[str, Any],
    graph_traces: list[dict[str, Any]],
) -> dict[str, Any]:
    action_id = safe_text(action.get("normalized_action_id"))
    claim = action_claim(action)
    terms = infer_action_terms(action, structured_incident)

    source_chunks = bind_source_chunks(
        action,
        evidence_results,
        terms,
    )
    matched_rules = bind_rules(
        action,
        rule_matches,
        terms,
    )

    chunk_ids = [
        chunk["chunk_id"]
        for chunk in source_chunks
        if chunk.get("chunk_id")
    ]

    relevant_traces = find_relevant_graph_traces(
        graph_traces,
        chunk_ids=chunk_ids,
        terms=terms,
        limit=5,
    )

    conflicts = detect_conflicting_rules(matched_rules, terms)

    support_level = support_level_for(
        source_chunks,
        matched_rules,
        relevant_traces,
    )
    citation_coverage = citation_coverage_for(
        source_chunks,
        matched_rules,
        relevant_traces,
    )
    evidence_status = evidence_status_for(
        support_level,
        conflicts,
    )

    notes = [
        "Evidence bundle is an assistive explanation object, not field execution authorization.",
        "LLM is not used to generate evidence ids, chunk ids, rule ids, or graph traces.",
    ]

    if evidence_status == "missing":
        notes.append(
            "Missing evidence means the current local knowledge base has no bound evidence for this action; it does not prove the rule is absent in reality."
        )

    if evidence_status == "conflicting":
        notes.append(
            "Conflicting evidence candidate must be reviewed by a human before use."
        )

    return {
        "bundle_id": stable_bundle_id(action_id, claim),
        "action_id": action_id,
        "action_group": action.get("action_group"),
        "claim": claim,
        "support_level": support_level,
        "source_chunks": source_chunks,
        "matched_rules": matched_rules,
        "graph_traces": relevant_traces,
        "evidence_status": evidence_status,
        "citation_coverage": citation_coverage,
        "missing_evidence": evidence_status == "missing",
        "conflicting_evidence": conflicts,
        "needs_human_review": bool(
            action.get("requires_human_confirmation")
            or evidence_status in {"missing", "conflicting"}
        ),
        "llm_used": False,
        "generation_method": "deterministic_action_evidence_binding_v1",
        "notes": notes,
    }


def build_citation_audit(
    bundles: list[dict[str, Any]],
) -> dict[str, Any]:
    total_actions = len(bundles)
    actions_with_evidence = sum(
        bundle.get("evidence_status") != "missing"
        for bundle in bundles
    )
    missing_evidence_actions = [
        {
            "action_id": bundle.get("action_id"),
            "bundle_id": bundle.get("bundle_id"),
            "claim": bundle.get("claim"),
        }
        for bundle in bundles
        if bundle.get("evidence_status") == "missing"
    ]

    return {
        "total_actions": total_actions,
        "actions_with_evidence": actions_with_evidence,
        "citation_coverage": (
            round(actions_with_evidence / total_actions, 3)
            if total_actions
            else 0.0
        ),
        "missing_evidence_actions": missing_evidence_actions,
    }


def build_missing_evidence_summary(
    bundles: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        {
            "action_id": bundle.get("action_id"),
            "bundle_id": bundle.get("bundle_id"),
            "claim": bundle.get("claim"),
            "note": "No local source_chunks, matched_rules, or graph_traces were bound.",
        }
        for bundle in bundles
        if bundle.get("evidence_status") == "missing"
    ]


def build_conflicting_evidence_summary(
    bundles: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []

    for bundle in bundles:
        for conflict in as_list(bundle.get("conflicting_evidence")):
            if not isinstance(conflict, dict):
                continue

            conflicts.append(
                {
                    "action_id": bundle.get("action_id"),
                    "bundle_id": bundle.get("bundle_id"),
                    "claim": bundle.get("claim"),
                    **conflict,
                }
            )

    return conflicts


def build_evidence_bundles(
    *,
    agent_brain: dict[str, Any],
    structured_incident: dict[str, Any] | None = None,
    rule_matches: dict[str, Any] | None = None,
    evidence_results: dict[str, Any] | None = None,
    graph_traces: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    rule_matches = rule_matches or {}
    evidence_results = evidence_results or {}
    graph_traces = graph_traces or []

    actions = collect_agent_actions(agent_brain)

    bundles = [
        build_evidence_bundle_for_action(
            action,
            structured_incident=structured_incident,
            rule_matches=rule_matches,
            evidence_results=evidence_results,
            graph_traces=graph_traces,
        )
        for action in actions
    ]

    missing_summary = build_missing_evidence_summary(bundles)
    conflict_summary = build_conflicting_evidence_summary(bundles)
    citation_audit = build_citation_audit(bundles)

    return {
        "stage": "graphrag_evidence_bundle_v1",
        "mode": "deterministic_evidence_fusion",
        "bundle_count": len(bundles),
        "bundles": bundles,
        "citation_audit": citation_audit,
        "missing_evidence_summary": missing_summary,
        "conflicting_evidence_summary": conflict_summary,
        "llm_used": False,
        "safety_boundary": {
            "evidence_bundle_is_assistive_explanation_only": True,
            "not_real_world_execution_authorization": True,
            "missing_evidence_means_local_kb_gap_only": True,
            "conflicting_evidence_requires_human_review": True,
        },
    }
