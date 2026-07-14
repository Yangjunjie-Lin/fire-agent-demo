"""Canonical evidence registry built before Agent Brain.

This registry is the single upstream source for action supports and composer
citations. It does not invent IDs; it only indexes assets already retrieved by
selected modules.
"""

from __future__ import annotations

from typing import Any


def _safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def build_evidence_registry(
    *,
    rule_matches: dict[str, Any] | None = None,
    evidence_results: dict[str, Any] | None = None,
    tool_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Index retrieved rules, evidence chunks, and dynamic states."""
    rules = []
    for idx, item in enumerate(_safe_list(_safe_dict(rule_matches).get("matches"))):
        if not isinstance(item, dict):
            continue
        rule_id = str(item.get("rule_id") or item.get("id") or "").strip()
        if not rule_id:
            continue
        rules.append(
            {
                "rule_id": rule_id,
                "title": item.get("title") or item.get("name"),
                "topics": _safe_list(item.get("topics") or item.get("evidence_topics")),
                "risk_signals": _safe_list(item.get("risk_signals")),
                "score": item.get("score"),
                "provenance": "rule_evidence_layer",
                "source_metadata": {
                    "source_id": item.get("source_id"),
                    "rank": idx,
                },
            }
        )

    evidence = []
    for idx, item in enumerate(_safe_list(_safe_dict(evidence_results).get("matches"))):
        if not isinstance(item, dict):
            continue
        evidence_id = str(
            item.get("chunk_id") or item.get("evidence_id") or item.get("id") or ""
        ).strip()
        if not evidence_id:
            continue
        evidence.append(
            {
                "evidence_id": evidence_id,
                "chunk_id": evidence_id,
                "title": item.get("title") or item.get("topic"),
                "topics": _safe_list(item.get("topics") or item.get("evidence_topics")),
                "risk_signals": _safe_list(item.get("risk_signals")),
                "score": item.get("score") or item.get("retrieval_score"),
                "provenance": "knowledge_evidence_layer",
                "source_metadata": {
                    "source_id": item.get("source_id"),
                    "rank": idx,
                },
            }
        )

    states = []
    tool_payload = _safe_dict(tool_results)
    for key, value in _safe_dict(tool_payload.get("tool_results")).items():
        state_id = str(key)
        states.append(
            {
                "state_id": state_id,
                "title": state_id,
                "topics": [],
                "risk_signals": _safe_list(tool_payload.get("dynamic_risk_signals")),
                "score": None,
                "provenance": "dynamic_state_layer",
                "source_metadata": {
                    "state_source": tool_payload.get("state_source"),
                    "payload_keys": sorted(_safe_dict(value).keys())
                    if isinstance(value, dict)
                    else [],
                },
            }
        )

    return {
        "schema": "evidence_registry_v1",
        "rules": rules,
        "evidence": evidence,
        "states": states,
        "rule_ids": [item["rule_id"] for item in rules],
        "evidence_ids": [item["evidence_id"] for item in evidence],
        "state_ids": [item["state_id"] for item in states],
    }


def select_supports_for_action(
    *,
    action: dict[str, Any],
    registry: dict[str, Any],
    risk_signals: list[str] | None = None,
) -> dict[str, list[str]]:
    """Select action-specific supports from the registry (no blanket binding)."""
    signals = set(str(s) for s in (risk_signals or []) + _safe_list(action.get("risk_signals")))
    action_id = str(action.get("action_id") or action.get("id") or "").lower()
    text_blob = " ".join(
        str(action.get(key) or "")
        for key in ("text", "description", "title", "rationale", "action_id")
    ).lower()
    topics = {str(t).lower() for t in _safe_list(action.get("evidence_topics"))}
    tokens = {
        tok
        for tok in action_id.replace("-", "_").split("_")
        if len(tok) > 2
    }
    tokens.update(tok for tok in text_blob.replace("，", " ").replace(",", " ").split() if len(tok) > 1)

    def _overlap(title: str, item_topics: set[str], item_signals: set[str]) -> int:
        score = 0
        title_l = title.lower()
        if signals & item_signals:
            score += 3
        if topics & item_topics:
            score += 2
        for tok in tokens:
            if tok and tok in title_l:
                score += 1
        # Domain keyword bridges when retrieval metadata is sparse.
        bridges = (
            ("rescue", ("救援", "搜救", "被困", "rescue")),
            ("electrical", ("电气", "断电", "power", "electrical")),
            ("smoke", ("浓烟", "烟气", "smoke")),
            ("route", ("通道", "疏散", "route", "出口")),
            ("confirm", ("确认", "人工", "human")),
        )
        for needle, words in bridges:
            if needle in action_id or needle in text_blob:
                if any(w in title_l for w in words):
                    score += 1
        return score

    scored_rules: list[tuple[int, str]] = []
    for rule in _safe_list(registry.get("rules")):
        if not isinstance(rule, dict):
            continue
        score = _overlap(
            str(rule.get("title") or ""),
            {str(t).lower() for t in _safe_list(rule.get("topics"))},
            {str(s) for s in _safe_list(rule.get("risk_signals"))},
        )
        if score > 0:
            scored_rules.append((score, str(rule["rule_id"])))
    scored_rules.sort(key=lambda item: (-item[0], item[1]))

    scored_evidence: list[tuple[int, str]] = []
    for item in _safe_list(registry.get("evidence")):
        if not isinstance(item, dict):
            continue
        score = _overlap(
            str(item.get("title") or ""),
            {str(t).lower() for t in _safe_list(item.get("topics"))},
            {str(s) for s in _safe_list(item.get("risk_signals"))},
        )
        if score > 0:
            scored_evidence.append((score, str(item["evidence_id"])))
    scored_evidence.sort(key=lambda item: (-item[0], item[1]))

    state_ids: list[str] = []
    for state in _safe_list(registry.get("states")):
        if not isinstance(state, dict):
            continue
        state_id = str(state.get("state_id") or "")
        state_signals = {str(s) for s in _safe_list(state.get("risk_signals"))}
        sid_l = state_id.lower()
        if signals & state_signals:
            state_ids.append(state_id)
        elif any(tok in sid_l for tok in ("route", "sensor", "occupancy", "equipment", "resource")):
            if any(
                tok in action_id or tok in text_blob
                for tok in ("route", "sensor", "smoke", "occupancy", "stale", "rescue", "equipment", "resource", "confirm")
            ):
                state_ids.append(state_id)

    # If metadata is sparse but retrieval returned assets, attach the single
    # highest-ranked overlapping asset only (still not blanket top-k to all).
    rule_ids = [rid for _, rid in scored_rules[:2]]
    evidence_ids = [eid for _, eid in scored_evidence[:2]]
    if not rule_ids and _safe_list(registry.get("rules")) and scored_rules == []:
        # weak fallback: only when action text shares commercial/fire domain terms
        if any(tok in text_blob for tok in ("火", "烟", "救援", "疏散", "电气", "确认", "fire", "smoke", "rescue")):
            top = _safe_list(registry.get("rules"))[0]
            if isinstance(top, dict) and top.get("rule_id"):
                rule_ids = [str(top["rule_id"])]
    if not evidence_ids and _safe_list(registry.get("evidence")):
        if any(tok in text_blob for tok in ("火", "烟", "救援", "疏散", "电气", "确认", "fire", "smoke", "rescue")):
            top = _safe_list(registry.get("evidence"))[0]
            if isinstance(top, dict) and top.get("evidence_id"):
                evidence_ids = [str(top["evidence_id"])]

    return {
        "supporting_rule_ids": list(dict.fromkeys(rule_ids))[:3],
        "supporting_evidence_chunk_ids": list(dict.fromkeys(evidence_ids))[:3],
        "supporting_state_ids": list(dict.fromkeys(state_ids))[:3],
    }
