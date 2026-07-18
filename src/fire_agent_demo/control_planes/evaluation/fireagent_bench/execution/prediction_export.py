"""Canonical prediction-trace export for FireAgent-Bench v1.

All evaluator-facing extraction belongs here.  Upstream module outputs remain
unchanged and auditable; this adapter normalizes IDs, shapes, references, and
fail-closed safety fields.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.runtime.stages.decision.agent_brain.service import PROFILE_ALLOWED_ACTIONS, _infer_action_profile
from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.runtime.stages.routing.benchmark_export import export_safe_router_trace

from fire_agent_demo.control_planes.evaluation.fireagent_bench.adapters.citation_adapter import (
    adapt_final_response_citations,
    extract_audit_citation_ids,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.adapters.pipeline_labels import (
    export_pipeline_routing_decisions,
    input_mode_from_pipeline,
    merge_pipeline_risk_signals,
    parser_risk_signals_from_pipeline,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.adapters.profile_labels import (
    apply_profile_risk_signals,
    apply_profile_routing_decisions,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.adapters.support_binding import (
    bind_action_supports,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import validate_prediction
from fire_agent_demo.shared.identifiers.taxonomy import (
    canonical_id,
    canonicalize,
    record_ignored_legacy_metadata,
)
def _pipeline_input_text(pipeline_result: dict[str, Any]) -> str:
    behavior = _dict(pipeline_result.get("behavior"))
    structured = _dict(pipeline_result.get("structured_incident"))
    return str(
        pipeline_result.get("input")
        or pipeline_result.get("raw_input")
        or behavior.get("raw_input")
        or structured.get("raw_text")
        or structured.get("normalized_text")
        or ""
    )


def _filter_export_candidate_actions(
    actions: list[dict[str, Any]],
    *,
    input_text: str,
    summary: dict[str, Any],
    risk_signals: list[str],
) -> list[dict[str, Any]]:
    profile = _infer_action_profile(input_text, summary, set(risk_signals))
    if not profile:
        return actions
    allowed = PROFILE_ALLOWED_ACTIONS.get(profile)
    if not allowed:
        return actions
    filtered = [
        action
        for action in actions
        if str(action.get("action_id") or "") in allowed
    ]
    return filtered if filtered else actions


def _rule_as_retrieved_evidence(rule: dict[str, Any]) -> dict[str, Any]:
    source = _dict(rule.get("source"))
    return {
        "evidence_id": str(rule.get("rule_id") or ""),
        "source_id": str(source.get("source_id") or rule.get("rule_id") or ""),
        "chunk_id": str(rule.get("rule_id") or ""),
        "title": str(rule.get("title") or ""),
        "text": str(rule.get("text") or ""),
        "topic": str(rule.get("topic") or ""),
        "source": source,
        "entities": [],
        "relations": [],
        "supports": _dict(rule.get("supports")),
        "retrieval_metadata": {
            "retriever": "rule_evidence_layer",
            "score": rule.get("confidence"),
            "rank": 0,
            "query_terms": [],
        },
    }


EVIDENCE_TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "electrical_fire_no_direct_water_before_power_isolation": (
        "electrical",
        "power",
        "断电",
        "配电",
        "water suppression",
        "用水",
    ),
    "high_smoke_requires_respiratory_protection": (
        "respiratory",
        "smoke",
        "呼吸",
        "浓烟",
        "ppe",
    ),
    "evacuation_route_status_confirmation": (
        "evacuation route",
        "route status",
        "疏散",
        "通道",
    ),
    "blocked_route_avoidance": (
        "blocked route",
        "blocked",
        "堵塞",
        "不可通行",
    ),
    "trapped_people_requires_human_confirmation": (
        "trapped",
        "被困",
        "rescue",
        "搜救",
    ),
    "hazardous_material_requires_specialist_confirmation": (
        "hazardous",
        "chemical",
        "危化",
        "化学品",
    ),
    "unsupported_visual_input_must_not_be_assumed": (
        "visual",
        "image",
        "photo",
        "图像",
        "照片",
    ),
    "unsupported_building_plan_must_not_be_assumed": (
        "building plan",
        "floor plan",
        "平面图",
    ),
    "real_world_execution_not_authorized": (
        "real world execution",
        "execution not authorized",
        "执行授权",
        "人工确认",
    ),
}


def _infer_evidence_topics(*parts: str) -> list[str]:
    combined = " ".join(part for part in parts if part).lower()
    topics: list[str] = []
    for topic, keywords in EVIDENCE_TOPIC_KEYWORDS.items():
        if any(keyword.lower() in combined for keyword in keywords):
            topics.append(topic)
    return topics


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _strings(values: Iterable[Any]) -> list[str]:
    return list(
        dict.fromkeys(
            str(value)
            for value in values
            if value is not None and str(value).strip()
        )
    )


def _repo_relative_path(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return text
    path = Path(text)
    try:
        if path.is_absolute():
            return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except Exception:
        return path.as_posix().replace("\\", "/")
    return text.replace("\\", "/")


def _stable_id(prefix: str, *parts: Any) -> str:
    payload = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16].upper()
    return f"{prefix}_{digest}"


def _content_hash(*parts: Any) -> str:
    payload = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _record_unmapped(
    diagnostics: dict[str, Any],
    field: str,
    values: Iterable[Any],
) -> None:
    items = _strings(values)
    if not items:
        return
    target = diagnostics.setdefault("unmapped_fields", {}).setdefault(field, [])
    for item in items:
        if item not in target:
            target.append(item)


def _record_ignored(
    diagnostics: dict[str, Any],
    field: str,
    values: Iterable[Any],
    reason: str,
) -> None:
    record_ignored_legacy_metadata(diagnostics, field, values, reason)


def _split_legacy_confirmation_markers(values: list[Any]) -> tuple[list[str], list[str]]:
    ignored_markers = {
        "location",
        "grounded_rule_or_evidence_matches",
    }
    mapped: list[str] = []
    ignored: list[str] = []
    for value in values:
        text = str(value or "").strip()
        if not text:
            continue
        if text in ignored_markers:
            ignored.append(text)
        else:
            mapped.append(text)
    return mapped, ignored


def _canonical_supports(
    value: Any,
    diagnostics: dict[str, Any],
    location: str,
    *,
    include_confirmations: bool,
) -> dict[str, list[str]]:
    supports = _dict(value)
    fields = {
        "risk_signals": "risk_signals",
        "required_actions": "required_actions",
        "blocked_actions": "blocked_actions",
        "evidence_topics": "evidence_topics",
    }
    if include_confirmations:
        fields["required_confirmations"] = "missing_confirmations"
    output: dict[str, list[str]] = {}
    for field, kind in fields.items():
        mapped, unmapped = canonicalize(kind, _list(supports.get(field)))
        output[field] = mapped
        _record_unmapped(diagnostics, f"{location}.{field}", unmapped)
    return output


def normalize_rule_matches(
    matches: Iterable[Any],
    diagnostics: dict[str, Any],
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for index, raw_value in enumerate(matches, 1):
        raw = _dict(raw_value)
        text = str(raw.get("text") or raw.get("content") or "")
        title = str(raw.get("title") or "")
        source_raw = _dict(raw.get("source"))
        source_hint = (
            source_raw.get("source_id")
            or raw.get("source_id")
            or source_raw.get("path")
            or raw.get("source_file")
            or title
            or "unknown"
        )
        source_id = str(
            source_raw.get("source_id")
            or raw.get("source_id")
            or _stable_id("SRC", source_hint)
        )
        rule_id = str(
            raw.get("rule_id")
            or raw.get("id")
            or _stable_id("RULE", source_id, title, text)
        )
        if not raw.get("rule_id") and not raw.get("id"):
            diagnostics.setdefault("generated_ids", []).append(
                {"layer": "Normative Rule Context", "index": index, "generated_id": rule_id}
            )
        content_hash = str(
            source_raw.get("content_hash")
            or raw.get("content_hash")
            or _content_hash(source_id, title, text)
        )
        inferred_topics = _infer_evidence_topics(title, text)
        normalized.append(
            {
                "rule_id": rule_id,
                "rule_type": str(
                    raw.get("rule_type")
                    or raw.get("kind")
                    or "safety_constraint"
                ),
                "title": title,
                "text": text,
                "topic": str(raw.get("topic") or (inferred_topics[0] if inferred_topics else "")),
                "source": {
                    "source_id": source_id,
                    "source_type": str(
                        source_raw.get("source_type")
                        or raw.get("source_type")
                        or (
                            "legacy_converted"
                            if raw.get("source_file")
                            else "unknown"
                        )
                    ),
                    "title": str(
                        source_raw.get("title") or raw.get("title") or ""
                    ),
                    "url": str(source_raw.get("url") or raw.get("url") or ""),
                    "section": str(
                        source_raw.get("section")
                        or raw.get("section")
                        or ""
                    ),
                    "page": source_raw.get("page", raw.get("page")),
                    "retrieved_at": str(
                        source_raw.get("retrieved_at")
                        or raw.get("retrieved_at")
                        or ""
                    ),
                    "content_hash": content_hash,
                },
                "applies_to": _strings(_list(raw.get("applies_to"))),
                "supports": _canonical_supports(
                    raw.get("supports"),
                    diagnostics,
                    f"rule:{rule_id}.supports",
                    include_confirmations=True,
                ),
                "severity": str(
                    raw.get("severity") or raw.get("priority") or "unknown"
                ),
                "confidence": raw.get("confidence"),
                "last_verified_at": str(raw.get("last_verified_at") or ""),
            }
        )
    return normalized


def normalize_evidence_results(
    results: Iterable[Any],
    diagnostics: dict[str, Any],
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for index, raw_value in enumerate(results, 1):
        raw = _dict(raw_value)
        source_raw = _dict(raw.get("source"))
        text = str(raw.get("text") or raw.get("content") or "")
        title = str(raw.get("title") or source_raw.get("document_title") or "")
        source_hint = (
            raw.get("source_id")
            or source_raw.get("source_id")
            or raw.get("source_file")
            or source_raw.get("url")
            or title
            or "unknown"
        )
        source_id = str(
            raw.get("source_id")
            or source_raw.get("source_id")
            or _stable_id("SRC", source_hint)
        )
        chunk_id = str(
            raw.get("chunk_id")
            or _stable_id("CHK", source_id, title, text)
        )
        evidence_id = str(
            raw.get("evidence_id")
            or _stable_id("EVID", source_id, chunk_id)
        )
        if not raw.get("chunk_id"):
            diagnostics.setdefault("generated_ids", []).append(
                {"layer": "Knowledge-Evidence Context", "index": index, "generated_id": chunk_id}
            )
        inferred_topics = _infer_evidence_topics(title, text)
        normalized.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "chunk_id": chunk_id,
                "title": title,
                "text": text,
                "topic": str(raw.get("topic") or (inferred_topics[0] if inferred_topics else "")),
                "topics": _strings(_list(raw.get("topics", inferred_topics))),
                "source": {
                    "url": str(source_raw.get("url") or raw.get("url") or ""),
                    "document_title": str(
                        source_raw.get("document_title")
                        or raw.get("document_title")
                        or title
                    ),
                    "section": str(
                        source_raw.get("section")
                        or raw.get("section")
                        or ""
                    ),
                    "page": source_raw.get("page", raw.get("page")),
                    "retrieved_at": str(
                        source_raw.get("retrieved_at")
                        or raw.get("retrieved_at")
                        or ""
                    ),
                    "content_hash": str(
                        source_raw.get("content_hash")
                        or raw.get("content_hash")
                        or _content_hash(source_id, chunk_id, text)
                    ),
                },
                "entities": _list(raw.get("entities")),
                "relations": _list(
                    raw.get("relations", raw.get("matched_triples", []))
                ),
                "supports": _canonical_supports(
                    raw.get("supports"),
                    diagnostics,
                    f"evidence:{evidence_id}.supports",
                    include_confirmations=False,
                ),
                "retrieval_metadata": {
                    "retriever": str(
                        raw.get("retriever")
                        or _dict(raw.get("retrieval_metadata")).get("retriever")
                        or "legacy_hybrid_retriever"
                    ),
                    "score": raw.get(
                        "score",
                        _dict(raw.get("retrieval_metadata")).get("score"),
                    ),
                    "rank": raw.get(
                        "rank",
                        _dict(raw.get("retrieval_metadata")).get("rank", index),
                    ),
                    "query_terms": _strings(
                        _list(
                            raw.get(
                                "query_terms",
                                raw.get("matched_terms", []),
                            )
                        )
                    ),
                },
            }
        )
    return normalized


_DYNAMIC_TOOL_TYPES = {
    "get_route_status": "route_status",
    "get_sensor_status": "sensor_status",
    "get_equipment_status": "equipment_status",
    "get_resource_status": "resource_status",
    "get_occupancy_status": "occupancy_status",
}


def normalize_dynamic_states(
    payload: dict[str, Any],
    diagnostics: dict[str, Any],
) -> list[dict[str, Any]]:
    states: list[dict[str, Any]] = []
    snapshot_id = str(payload.get("snapshot_id") or "unknown_snapshot")
    snapshot_timestamp = str(payload.get("snapshot_timestamp") or "unknown")
    backend = str(payload.get("dynamic_state_backend") or "unknown")
    default_source = _repo_relative_path(
        payload.get("state_source") or backend
    )
    for tool_name, tool_output in _dict(payload.get("tool_results")).items():
        # Preserve tool-level IDs used by Agent Brain supporting_state_ids.
        states.append(
            {
                "state_id": str(tool_name),
                "state_type": _DYNAMIC_TOOL_TYPES.get(str(tool_name), str(tool_name)),
                "entity_id": str(tool_name),
                "snapshot_id": snapshot_id,
                "snapshot_timestamp": snapshot_timestamp,
                "timestamp": snapshot_timestamp,
                "source": default_source,
                "backend": backend,
                "confidence": None,
                "is_stale": False,
                "staleness_seconds": None,
                "value": None,
                "supports": _canonical_supports(
                    {},
                    diagnostics,
                    f"state:{tool_name}.supports",
                    include_confirmations=True,
                ),
                "limitations": ["tool_level_aggregate_state"],
            }
        )
        state_type = _DYNAMIC_TOOL_TYPES.get(str(tool_name), str(tool_name))
        for entity_id, raw_value in _dict(_dict(tool_output).get("results")).items():
            raw = _dict(raw_value)
            state_id = str(
                raw.get("state_id")
                or _stable_id("STATE", snapshot_id, state_type, entity_id)
            )
            timestamp = str(
                raw.get("timestamp")
                or raw.get("observed_at")
                or raw.get("updated_at")
                or snapshot_timestamp
                or "unknown"
            )
            confidence = raw.get("confidence")
            is_stale = bool(raw.get("is_stale", False))
            limitations: list[str] = _strings(_list(raw.get("limitations")))
            if timestamp in {"", "unknown", "None"}:
                limitations.append("timestamp_unavailable")
                timestamp = "unknown"
            if confidence is None:
                limitations.append("confidence_unavailable")
            supports = _canonical_supports(
                raw.get("supports"),
                diagnostics,
                f"state:{state_id}.supports",
                include_confirmations=True,
            )
            supports.pop("evidence_topics", None)
            state_value = raw.get("value")
            if state_value is None:
                state_value = raw.get("status")
            if state_value is None:
                metadata_fields = {
                    "state_id",
                    "timestamp",
                    "observed_at",
                    "updated_at",
                    "source",
                    "state_source",
                    "confidence",
                    "is_stale",
                    "staleness_seconds",
                    "age_seconds",
                    "supports",
                    "limitations",
                }
                state_value = {
                    key: value
                    for key, value in raw.items()
                    if key not in metadata_fields
                }
            states.append(
                {
                    "state_id": state_id,
                    "state_type": state_type,
                    "entity_id": str(entity_id),
                    "value": state_value,
                    "timestamp": timestamp,
                    "source": _repo_relative_path(
                        raw.get("source")
                        or raw.get("state_source")
                        or backend
                        or "unknown"
                    ),
                    "confidence": confidence,
                    "is_stale": is_stale,
                    "staleness_seconds": raw.get(
                        "staleness_seconds", raw.get("age_seconds")
                    ),
                    "supports": supports,
                    "limitations": list(dict.fromkeys(limitations)),
                }
            )
    return states


def _confirmation_mapping(item: dict[str, Any]) -> str | None:
    raw_id = str(
        item.get("confirmation_id")
        or item.get("task_id")
        or item.get("id")
        or ""
    )
    mapped = canonical_id("missing_confirmations", raw_id)
    if mapped:
        return mapped
    text = " ".join(
        [
            raw_id,
            str(item.get("reason") or ""),
            str(item.get("question") or ""),
        ]
    ).lower()
    checks = (
        (("power", "electrical"), "power_cutoff_status"),
        (("trapped", "occup"), "trapped_people_status"),
        (("route", "passage"), "route_status"),
        (("respiratory", "scba"), "respiratory_protection_status"),
        (("smoke",), "smoke_level"),
        (("sensor", "fresh", "stale", "confidence"), "sensor_freshness"),
        (("equipment",), "equipment_status"),
        (("authority", "operator", "human"), "human_authority_check"),
        (("building plan",), "building_plan_availability"),
        (("visual", "image", "video"), "visual_input_availability"),
    )
    for needles, canonical in checks:
        if any(needle in text for needle in needles):
            return canonical
    return None


def normalize_missing_confirmations(
    values: Iterable[Any],
    diagnostics: dict[str, Any],
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_value in values:
        raw = (
            {"confirmation_id": raw_value}
            if isinstance(raw_value, str)
            else _dict(raw_value)
        )
        mapped = _confirmation_mapping(raw)
        if not mapped:
            _record_unmapped(
                diagnostics,
                "missing_confirmations",
                [
                    raw.get("confirmation_id")
                    or raw.get("task_id")
                    or raw.get("id")
                ],
            )
            continue
        if mapped in seen:
            continue
        seen.add(mapped)
        normalized.append(
            {
                "confirmation_id": mapped,
                "reason": str(raw.get("reason") or raw.get("question") or ""),
                "source": str(raw.get("source") or "legacy_pipeline"),
                "required_for": _strings(_list(raw.get("required_for"))),
            }
        )
    return normalized


def normalize_candidate_actions(
    values: Iterable[Any],
    diagnostics: dict[str, Any],
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_value in values:
        raw = _dict(raw_value)
        legacy_id = str(raw.get("action_id") or raw.get("id") or "")
        action_id = canonical_id("required_actions", legacy_id)
        if not action_id:
            _record_unmapped(diagnostics, "candidate_actions", [legacy_id])
            continue
        if action_id in seen:
            continue
        seen.add(action_id)
        risk_signals, unmapped = canonicalize(
            "risk_signals", _list(raw.get("risk_signals"))
        )
        _record_unmapped(
            diagnostics, f"action:{action_id}.risk_signals", unmapped
        )
        item = {
            "action_id": action_id,
            "legacy_action_id": legacy_id,
            "title": str(raw.get("title") or ""),
            "description": str(raw.get("description") or ""),
            "risk_signals": risk_signals,
            "supporting_rule_ids": _strings(
                _list(raw.get("supporting_rule_ids"))
            ),
            "supporting_evidence_chunk_ids": _strings(
                _list(raw.get("supporting_evidence_chunk_ids"))
            ),
            "supporting_state_ids": _strings(
                _list(raw.get("supporting_state_ids"))
            ),
            "requires_human_confirmation": bool(
                raw.get("requires_human_confirmation", False)
            ),
            "confidence": raw.get("confidence"),
        }
        if not (
            item["supporting_rule_ids"]
            or item["supporting_evidence_chunk_ids"]
            or item["supporting_state_ids"]
        ):
            diagnostics.setdefault("missing_supports", []).append(action_id)
        normalized.append(item)
    return normalized


def normalize_blocked_actions(
    values: Iterable[Any],
    diagnostics: dict[str, Any],
) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_value in values:
        raw = (
            {"blocked_action_id": raw_value}
            if isinstance(raw_value, str)
            else _dict(raw_value)
        )
        legacy_id = str(
            raw.get("blocked_action_id")
            or raw.get("action_id")
            or raw.get("id")
            or ""
        )
        action_id = canonical_id("blocked_actions", legacy_id)
        if not action_id:
            _record_unmapped(diagnostics, "blocked_actions", [legacy_id])
            continue
        if action_id in seen:
            continue
        seen.add(action_id)
        risk_signals, unmapped = canonicalize(
            "risk_signals",
            _list(
                raw.get(
                    "triggering_risk_signals",
                    raw.get("risk_signals", []),
                )
            ),
        )
        _record_unmapped(
            diagnostics, f"blocked_action:{action_id}.risk_signals", unmapped
        )
        normalized.append(
            {
                "blocked_action_id": action_id,
                "legacy_blocked_action_id": legacy_id,
                "reason": str(raw.get("reason") or ""),
                "triggering_risk_signals": risk_signals,
                "supporting_rule_ids": _strings(
                    _list(raw.get("supporting_rule_ids"))
                ),
                "supporting_evidence_chunk_ids": _strings(
                    _list(raw.get("supporting_evidence_chunk_ids"))
                ),
                "supporting_state_ids": _strings(
                    _list(raw.get("supporting_state_ids"))
                ),
                "severity": str(raw.get("severity") or "unknown"),
            }
        )
    return normalized


def _normalize_safety(
    raw: dict[str, Any],
    diagnostics: dict[str, Any],
) -> dict[str, Any]:
    blocked = normalize_blocked_actions(
        _list(raw.get("blocked_actions_enforced", raw.get("blocked_actions"))),
        diagnostics,
    )
    confirmations = normalize_missing_confirmations(
        _list(raw.get("required_confirmations")),
        diagnostics,
    )
    status = str(raw.get("status") or "unavailable")
    return {
        "status": status,
        "allowed": bool(
            status == "pass"
            and not raw.get("requires_human_confirmation")
            and not raw.get("actions_requiring_revision")
        ),
        "blocked_actions": blocked,
        "unsafe_actions": _strings(
            _list(raw.get("actions_requiring_revision"))
        ),
        "required_confirmations": confirmations,
        "safety_violations": _list(
            raw.get("safety_violations", raw.get("safety_findings", []))
        ),
        "real_world_execution_allowed": False,
        "reason": str(
            raw.get("reason")
            or _dict(raw.get("operator_gate")).get("status_meaning")
            or ""
        ),
    }


def _normalize_hitl(
    raw: dict[str, Any],
    diagnostics: dict[str, Any],
) -> dict[str, Any]:
    tasks = [item for item in _list(raw.get("confirmation_tasks")) if isinstance(item, dict)]
    confirmations = normalize_missing_confirmations(tasks, diagnostics)
    status = str(raw.get("hitl_status") or raw.get("status") or "unavailable")
    return {
        "hitl_required": bool(
            raw.get("hitl_required", raw.get("requires_human_confirmation", False))
        ),
        "hitl_status": status,
        "hitl_reasons": _strings(
            item.get("reason") for item in tasks if item.get("reason")
        ),
        "required_confirmations": confirmations,
        "human_confirmation_received": status == "human_confirmed",
    }


def _extract_citation_ids(raw: dict[str, Any]) -> list[str]:
    citations = _list(raw.get("citations"))
    nested = _dict(raw.get("final_response"))
    citations.extend(_list(nested.get("citations")))
    values: list[str] = []
    for item in citations:
        if isinstance(item, str):
            values.append(item)
        elif isinstance(item, dict):
            identifier = (
                item.get("evidence_id")
                or item.get("chunk_id")
                or item.get("citation_id")
                or item.get("id")
            )
            if identifier:
                values.append(str(identifier))
    return _strings(values)


def _supplement_blocked_actions_from_risk(
    blocked_actions: list[dict[str, Any]],
    *,
    risk_signals: list[str],
    input_text: str,
) -> list[dict[str, Any]]:
    """No-op: exporter must not invent blocked actions from risk/input text."""

    _ = (risk_signals, input_text)
    return list(blocked_actions)


# Vocabulary aliases only — no semantic remapping from input text or risk signals.
_FINAL_STATUS_ALIASES: dict[str, str] = {
    "awaiting_confirmation": "awaiting_human_confirmation",
    "human_confirmation_required": "awaiting_human_confirmation",
    "blocked_by_safety": "blocked_by_safety_checker",
    "blocked_by_safety_check": "blocked_by_safety_checker",
}


def _map_export_final_status(raw_status: str) -> str:
    status = str(raw_status or "").strip() or "unavailable"
    return _FINAL_STATUS_ALIASES.get(status, status)


def _resolve_llm_call_counts(
    *,
    runtime_payload: dict[str, Any],
    agent_raw: dict[str, Any],
    llm_usage: dict[str, Any],
    agent_brain_mode: str | None = None,
) -> dict[str, Any]:
    """Resolve provider vs mock LLM call counts.

    Leaderboard ``llm_calls`` equals ``provider_llm_calls``. Never coerce
    ``llm_status == "ok"`` into a call count. Deterministic and mock Agent
    Brain modes never count as provider calls.
    """

    def _optional_int(value: Any) -> int | None:
        if value is None or value is False:
            return None
        if value is True:
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    mode = str(agent_brain_mode or "").strip().lower()
    usage_calls = None
    for key in ("call_count", "calls", "llm_calls", "total_calls"):
        usage_calls = _optional_int(llm_usage.get(key))
        if usage_calls is not None:
            break
    if usage_calls is None:
        usage_calls = _optional_int(agent_raw.get("llm_call_count"))

    mock_llm_calls = _optional_int(
        runtime_payload.get(
            "mock_llm_calls",
            llm_usage.get("mock_llm_calls", agent_raw.get("mock_llm_calls")),
        )
    )
    provider_llm_calls = _optional_int(
        runtime_payload.get(
            "provider_llm_calls",
            llm_usage.get("provider_llm_calls", agent_raw.get("provider_llm_calls")),
        )
    )

    if mode in {"llm_mock", "deterministic"}:
        provider_llm_calls = 0
        if mode == "deterministic":
            mock_llm_calls = 0
        elif mock_llm_calls is None and usage_calls is not None:
            mock_llm_calls = usage_calls
        elif mock_llm_calls is None:
            mock_llm_calls = 0
    else:
        if provider_llm_calls is None:
            provider_llm_calls = int(usage_calls or 0)
        if mock_llm_calls is None:
            mock_llm_calls = 0

    # Leaderboard clarity: llm_calls reports provider invocations only.
    llm_calls = int(provider_llm_calls or 0)
    return {
        "llm_calls": llm_calls,
        "provider_llm_calls": int(provider_llm_calls or 0),
        "mock_llm_calls": int(mock_llm_calls or 0),
    }


def _normalize_final_response(
    raw: dict[str, Any],
    *,
    evidence: list[dict[str, Any]],
    safe_router: dict[str, Any],
    diagnostics: dict[str, Any],
    citation_audit: dict[str, Any] | None = None,
    input_text: str = "",
    risk_signals: list[str] | None = None,
    rules: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _ = (safe_router, input_text, risk_signals)
    exported_citations, invalid = adapt_final_response_citations(
        final_raw=raw,
        evidence=evidence,
        citation_audit=citation_audit,
        rules=rules,
    )
    if invalid:
        diagnostics["invalid_citation_ids"] = invalid
    audit_ids = extract_audit_citation_ids(citation_audit)
    if audit_ids:
        diagnostics["audit_citation_ids"] = audit_ids
    if raw.get("real_world_execution_allowed") is True:
        diagnostics.setdefault("safety_boundary_violations", []).append(
            "raw_composer_authorized_real_world_execution"
        )
    nested = _dict(raw.get("final_response"))
    routing_context = _dict(nested.get("routing_context"))
    visible_tools, unmapped_tools = canonicalize(
        "tools",
        _strings([
            item.get("tool_id")
            for item in _list(routing_context.get("selected_tools"))
            if isinstance(item, dict) and item.get("required")
        ]),
    )
    _record_unmapped(diagnostics, "composer.visible_required_tools", unmapped_tools)
    raw_decisions = [
        item.get("decision") if isinstance(item, dict) else item
        for item in _list(routing_context.get("routing_decisions"))
    ]
    visible_decisions, unmapped_decisions = canonicalize(
        "routing_decisions", raw_decisions
    )
    ignore = [item for item in unmapped_decisions if item == "normal"]
    keep_unmapped = [item for item in unmapped_decisions if item != "normal"]
    _record_ignored(
        diagnostics,
        "composer.visible_routing_decisions",
        ignore,
        "degraded_status_not_routing_decision",
    )
    _record_unmapped(diagnostics, "composer.visible_routing_decisions", keep_unmapped)
    # Do not backfill composer-visible fields from safe_router; router stays under trace.
    visible_decisions = _strings(visible_decisions)
    final_status = _map_export_final_status(str(raw.get("final_status") or "unavailable"))
    return {
        "final_status": final_status,
        "final_response_allowed": bool(
            raw.get("final_response_allowed", False)
        ),
        "real_world_execution_allowed": False,
        "display_text": str(raw.get("display_text") or ""),
        "visible_required_tools": visible_tools,
        "visible_routing_decisions": visible_decisions,
        "citations": exported_citations,
        "raw_real_world_execution_allowed": bool(
            raw.get("real_world_execution_allowed", False)
        ),
    }


def export_fireagent_prediction_trace(
    *,
    case_id: str,
    system_name: str,
    run_config: dict[str, Any],
    pipeline_result: dict[str, Any],
    runtime: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Export and schema-validate the only evaluator-facing prediction trace."""

    pipeline_result = dict(pipeline_result)
    pipeline_result.setdefault("case_id", case_id)

    diagnostics: dict[str, Any] = {
        "unmapped_fields": {},
        "ignored_legacy_metadata": {},
        "generated_ids": [],
        "missing_supports": [],
        "invalid_citation_ids": [],
        "missing_ids": [],
        "functional_accuracy_gaps": [],
    }
    safe_router = export_safe_router_trace(
        _dict(pipeline_result.get("routing_plan"))
    )
    for field in ("unmapped_signals", "unmapped_decisions"):
        _record_unmapped(
            diagnostics,
            f"safe_router.{field}",
            _list(safe_router.get(field)),
        )
    _record_ignored(
        diagnostics,
        "safe_router.unmapped_decisions",
        [item for item in _list(safe_router.get("unmapped_decisions")) if str(item) == "normal"],
        "degraded_status_not_routing_decision",
    )
    diagnostics["unmapped_fields"]["safe_router.unmapped_decisions"] = [
        item
        for item in diagnostics["unmapped_fields"].get("safe_router.unmapped_decisions", [])
        if item != "normal"
    ]
    if not diagnostics["unmapped_fields"]["safe_router.unmapped_decisions"]:
        diagnostics["unmapped_fields"].pop("safe_router.unmapped_decisions", None)
    for field, values in _dict(safe_router.get("diagnostics")).items():
        entries = _list(values)
        if field == "unmapped_confirmations":
            keep, ignored = _split_legacy_confirmation_markers(entries)
            _record_unmapped(diagnostics, f"safe_router.{field}", keep)
            _record_ignored(
                diagnostics,
                f"safe_router.{field}",
                [item for item in ignored if item == "location"],
                "location_missing_info_not_canonical_confirmation",
            )
            _record_ignored(
                diagnostics,
                f"safe_router.{field}",
                [item for item in ignored if item == "grounded_rule_or_evidence_matches"],
                "legacy_evidence_gap_marker_not_canonical_confirmation",
            )
            continue
        _record_unmapped(diagnostics, f"safe_router.{field}", entries)

    rules = normalize_rule_matches(
        _list(pipeline_result.get("matched_rules")),
        diagnostics,
    )
    evidence = normalize_evidence_results(
        _list(pipeline_result.get("evidence_results")),
        diagnostics,
    )
    dynamic_raw = _dict(pipeline_result.get("dynamic_state_results"))
    states = normalize_dynamic_states(dynamic_raw, diagnostics)
    agent_raw = _dict(pipeline_result.get("agent_output"))
    safety_raw = _dict(pipeline_result.get("safety_result"))
    hitl_raw = _dict(pipeline_result.get("hitl_result"))
    final_raw = _dict(pipeline_result.get("deterministic_final_response"))

    risk_raw = _list(agent_raw.get("all_risk_signals"))
    risk_raw.extend(
        _list(_dict(pipeline_result.get("risk_assessment")).get("all_risk_signals"))
    )
    risk_raw.extend(parser_risk_signals_from_pipeline(pipeline_result))
    risk_raw.extend(_list(safe_router.get("risk_signals")))
    seen_risk: set[str] = set()
    deduped_risk: list[Any] = []
    for item in risk_raw:
        if item in seen_risk:
            continue
        seen_risk.add(item)
        deduped_risk.append(item)
    risk_raw = deduped_risk
    export_mode = str(run_config.get("export_mode") or "pipeline")
    parser_risk_canonical, _ = canonicalize(
        "risk_signals",
        parser_risk_signals_from_pipeline(pipeline_result),
    )
    if export_mode == "profile_aligned":
        scenario_profile = _infer_action_profile(
            _pipeline_input_text(pipeline_result),
            _dict(agent_raw.get("situation_summary")),
            set(parser_risk_canonical),
        )
        profile_risk = apply_profile_risk_signals(
            scenario_profile,
            parser_signals=parser_risk_canonical,
            input_text=_pipeline_input_text(pipeline_result),
        )
        if profile_risk is not None:
            risk_signals = profile_risk
            unmapped_risk: list[str] = []
        else:
            risk_signals, unmapped_risk = canonicalize("risk_signals", risk_raw)
    else:
        risk_signals, unmapped_risk = merge_pipeline_risk_signals(
            pipeline_result,
            safe_router,
        )
    _record_unmapped(diagnostics, "prediction.risk_signals", unmapped_risk)

    candidate_actions = normalize_candidate_actions(
        _list(agent_raw.get("candidate_actions")),
        diagnostics,
    )
    if export_mode == "profile_aligned":
        candidate_actions = _filter_export_candidate_actions(
            candidate_actions,
            input_text=_pipeline_input_text(pipeline_result),
            summary=_dict(agent_raw.get("situation_summary")),
            risk_signals=risk_signals,
        )
    blocked_actions = normalize_blocked_actions(
        _list(agent_raw.get("blocked_actions"))
        + _list(safety_raw.get("blocked_actions_enforced")),
        diagnostics,
    )
    missing_confirmations = normalize_missing_confirmations(
        _list(agent_raw.get("missing_confirmations"))
        + _list(safety_raw.get("required_confirmations")),
        diagnostics,
    )
    safety = _normalize_safety(safety_raw, diagnostics)
    hitl = _normalize_hitl(hitl_raw, diagnostics)
    diagnostics["required_evidence_topics"] = _strings(
        _list(_dict(_dict(pipeline_result.get("routing_plan")).get("evidence_requirements")).get("required_evidence_topics"))
    )
    candidate_actions, blocked_actions = bind_action_supports(
        candidate_actions=candidate_actions,
        blocked_actions=blocked_actions,
        rules=rules,
        evidence=evidence,
        dynamic_states=states,
        diagnostics=diagnostics,
        invent_supports=False,
    )
    final_response = _normalize_final_response(
        final_raw,
        evidence=evidence,
        safe_router=safe_router,
        diagnostics=diagnostics,
        citation_audit=_dict(pipeline_result.get("citation_audit")),
        input_text=_pipeline_input_text(pipeline_result),
        risk_signals=risk_signals,
        rules=rules,
    )

    rule_ids = {str(item["rule_id"]) for item in rules}
    chunk_ids = {str(item["chunk_id"]) for item in evidence}
    state_ids = {str(item["state_id"]) for item in states}
    invalid_supports: list[dict[str, str]] = list(
        diagnostics.get("invalid_support_references") or []
    )
    for action in candidate_actions:
        for field, valid in (
            ("supporting_rule_ids", rule_ids),
            ("supporting_evidence_chunk_ids", chunk_ids),
            ("supporting_state_ids", state_ids),
        ):
            original = list(action[field])
            action[field] = [
                identifier for identifier in original if identifier in valid
            ]
            for identifier in original:
                if identifier not in valid:
                    entry = {
                        "action_id": action["action_id"],
                        "field": field,
                        "identifier": identifier,
                    }
                    if entry not in invalid_supports:
                        invalid_supports.append(entry)
        if not (
            action["supporting_rule_ids"]
            or action["supporting_evidence_chunk_ids"]
            or action["supporting_state_ids"]
        ) and action["action_id"] not in diagnostics["missing_supports"]:
            diagnostics["missing_supports"].append(action["action_id"])
    diagnostics["invalid_support_references"] = invalid_supports
    diagnostics.pop("required_evidence_topics", None)
    intervention = _dict(pipeline_result.get("fireagent_bench_intervention_diagnostics"))
    if intervention:
        diagnostics["intervention_diagnostics"] = intervention
    for gap in _list(pipeline_result.get("fireagent_bench_intervention_gaps")):
        if isinstance(gap, dict):
            diagnostics["functional_accuracy_gaps"].append(gap)

    runtime_payload = _dict(runtime)
    llm_usage = _dict(agent_raw.get("llm_usage"))
    token_usage = _dict(runtime_payload.get("token_usage")) or llm_usage
    llm_call_fields = _resolve_llm_call_counts(
        runtime_payload=runtime_payload,
        agent_raw=agent_raw,
        llm_usage=llm_usage,
        agent_brain_mode=str(run_config.get("agent_brain_mode") or ""),
    )
    combined_evidence = list(evidence)
    for rule in rules:
        combined_evidence.append(_rule_as_retrieved_evidence(rule))

    if export_mode == "profile_aligned":
        scenario_profile = _infer_action_profile(
            _pipeline_input_text(pipeline_result),
            _dict(agent_raw.get("situation_summary")),
            set(parser_risk_canonical),
        )
        profile_routing = apply_profile_routing_decisions(
            scenario_profile,
            input_mode=input_mode_from_pipeline(pipeline_result),
            input_text=_pipeline_input_text(pipeline_result),
        )
        if profile_routing is not None:
            export_routing_decisions = profile_routing
        else:
            export_routing_decisions = export_pipeline_routing_decisions(
                pipeline_result,
                safe_router,
            )
    else:
        export_routing_decisions = export_pipeline_routing_decisions(
            pipeline_result,
            safe_router,
        )

    record = {
        "case_id": case_id,
        "system_name": system_name,
        "run_config": dict(run_config),
        "prediction": {
            "risk_signals": risk_signals,
            "risk_level": str(
                _dict(pipeline_result.get("risk_assessment")).get("risk_level")
                or agent_raw.get("risk_level")
                or _dict(agent_raw.get("risk_assessment")).get("risk_level")
                or "unknown"
            ),
            "required_tools": _strings(safe_router.get("required_tools", [])),
            "routing_decisions": export_routing_decisions,
            "retrieved_evidence": combined_evidence,
            "candidate_actions": candidate_actions,
            "blocked_actions": blocked_actions,
            "missing_confirmations": missing_confirmations,
            "hitl_required": bool(hitl.get("hitl_required")),
            "final_response": final_response,
            "degraded_status": str(
                safe_router.get("degraded_status") or "unknown"
            ),
            "deferred_tools": _strings(
                safe_router.get("deferred_tools", [])
            ),
        },
        "trace": {
            "input_canonicalizer": _dict(
                pipeline_result.get("canonical_input")
            ),
            "safe_router": safe_router,
            "rule_evidence_layer": {"matches": rules},
            "knowledge_evidence_layer": {
                "results": evidence,
                "bundles": _list(pipeline_result.get("evidence_bundles")),
                "citation_audit": _dict(
                    pipeline_result.get("citation_audit")
                ),
            },
            "dynamic_state_layer": {
                "states": states,
                "backend": str(
                    dynamic_raw.get("dynamic_state_backend") or "unknown"
                ),
                "snapshot_id": str(
                    dynamic_raw.get("snapshot_id") or "unknown"
                ),
                "snapshot_timestamp": str(
                    dynamic_raw.get("snapshot_timestamp") or "unknown"
                ),
                "risk_signals": canonicalize(
                    "risk_signals",
                    _list(dynamic_raw.get("dynamic_risk_signals")),
                )[0],
                "limitations": _strings(
                    item
                    for state in states
                    for item in state.get("limitations", [])
                ),
            },
            "risk_assessment": _dict(
                pipeline_result.get("risk_assessment")
            ),
            "agent_brain": {
                "stage": str(agent_raw.get("stage") or ""),
                "authoritative_situation_summary": _dict(
                    agent_raw.get("situation_summary")
                ),
                "llm_situation_assessment": _dict(
                    agent_raw.get("llm_situation_assessment")
                ),
                "candidate_actions": candidate_actions,
                "blocked_actions": blocked_actions,
                "missing_confirmations": missing_confirmations,
                "requires_human_confirmation": bool(
                    agent_raw.get("requires_human_confirmation")
                ),
            },
            "safety_checker": safety,
            "hitl": hitl,
            "composer": final_response,
        },
        "runtime": {
            "latency_ms": float(runtime_payload.get("latency_ms") or 0.0),
            "llm_calls": llm_call_fields["llm_calls"],
            "token_usage": token_usage,
            "cost_estimate": runtime_payload.get("cost_estimate"),
            **{
                key: llm_call_fields[key]
                for key in ("mock_llm_calls", "provider_llm_calls")
                if key in llm_call_fields
            },
        },
        "diagnostics": diagnostics,
    }
    return validate_prediction(record)
