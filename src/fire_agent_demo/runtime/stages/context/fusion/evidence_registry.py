"""Canonical evidence registry built before Agent Brain.

This registry is the single upstream source for action supports and composer
citations. It does not invent IDs; it only indexes assets already retrieved by
selected modules.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from typing import Any


def _safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _stable_id(prefix: str, payload: Any) -> str:
    digest = (
        hashlib.sha256(
            json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode(
                "utf-8"
            )
        )
        .hexdigest()[:16]
        .upper()
    )
    return f"{prefix}_{digest}"


def _source_document_id(item: dict[str, Any]) -> str:
    return str(
        item.get("source_document_id")
        or item.get("document_id")
        or item.get("source_id")
        or item.get("source_group")
        or ""
    ).strip()


def _parse_aware_timestamp(value: Any) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    else:
        raise ValueError("timestamp is missing")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def _visual_freshness(
    captured_at: Any,
    *,
    evaluated_at: Any,
    ttl_seconds: float,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "freshness": "unknown",
        "freshness_assessable": False,
        "is_stale": None,
        "staleness_status": "unknown",
        "staleness_seconds": None,
        "evaluated_at": None,
        "reason": "capture_time_unknown",
    }
    if not captured_at:
        return result
    try:
        captured = _parse_aware_timestamp(captured_at)
    except (TypeError, ValueError):
        result["reason"] = "invalid_captured_at_timestamp"
        return result
    if evaluated_at is None:
        result["reason"] = "evaluation_time_unknown"
        return result
    try:
        evaluated = _parse_aware_timestamp(evaluated_at)
        ttl = float(ttl_seconds)
        if not math.isfinite(ttl) or ttl <= 0:
            raise ValueError("ttl must be positive and finite")
    except (TypeError, ValueError):
        result["reason"] = "freshness_policy_or_evaluation_invalid"
        return result
    age = (evaluated - captured).total_seconds()
    if age < 0:
        result["reason"] = "captured_at_after_evaluated_at"
        result["evaluated_at"] = evaluated.isoformat()
        return result
    stale = age > ttl
    result.update(
        {
            "freshness": "stale" if stale else "fresh",
            "freshness_assessable": True,
            "is_stale": stale,
            "staleness_status": "stale" if stale else "fresh",
            "staleness_seconds": round(age, 3),
            "evaluated_at": evaluated.isoformat(),
            "reason": "capture_time_evaluated",
        }
    )
    return result


def _graph_path_record(
    path: dict[str, Any], supporting_chunk_id: str
) -> dict[str, Any]:
    node_ids = [str(item) for item in _safe_list(path.get("node_ids"))]
    if not node_ids:
        node_ids = [
            str(path.get("from_triple_id") or ""),
            str(path.get("via_entity") or ""),
            supporting_chunk_id,
        ]
        node_ids = [item for item in node_ids if item]
    edge_ids = [str(item) for item in _safe_list(path.get("edge_ids"))]
    if not edge_ids and path.get("relation"):
        edge_ids = [_stable_id("EDGE", [node_ids, path.get("relation")])]
    path_id = str(path.get("graph_path_id") or "").strip() or _stable_id(
        "PATH", [node_ids, edge_ids, supporting_chunk_id]
    )
    score = float(path.get("path_score") or path.get("score") or 0.0)
    confidence = float(path.get("path_confidence") or path.get("confidence") or 0.0)
    return {
        "graph_path_id": path_id,
        "node_ids": node_ids,
        "edge_ids": edge_ids,
        "supporting_chunk_ids": list(
            dict.fromkeys(
                [supporting_chunk_id]
                + [str(item) for item in _safe_list(path.get("supporting_chunk_ids"))]
            )
        ),
        "path_score": score,
        "path_confidence": confidence,
        "reason": str(path.get("reason") or "bounded_graph_expansion"),
        "provenance": "knowledge_evidence_layer",
    }


def _state_records(tool_payload: dict[str, Any]) -> list[dict[str, Any]]:
    states: list[dict[str, Any]] = []
    dynamic_signals = _safe_list(tool_payload.get("dynamic_risk_signals"))
    state_source = tool_payload.get("state_source")
    for tool_id, result in _safe_dict(tool_payload.get("tool_results")).items():
        candidates: list[tuple[str, dict[str, Any]]] = []
        if isinstance(result, dict):
            if any(
                key in result
                for key in (
                    "state_id",
                    "entity_id",
                    "observed_at",
                    "updated_at",
                    "status",
                )
            ):
                candidates.append((str(tool_id), result))
            for collection_name in (
                "states",
                "observations",
                "routes",
                "equipment",
                "resources",
                "sensors",
                "occupancy",
            ):
                collection = result.get(collection_name)
                if isinstance(collection, dict):
                    candidates.extend(
                        (str(entity_key), value)
                        for entity_key, value in collection.items()
                        if isinstance(value, dict)
                    )
                elif isinstance(collection, list):
                    candidates.extend(
                        (str(index), value)
                        for index, value in enumerate(collection)
                        if isinstance(value, dict)
                    )
        if not candidates:
            candidates.append(
                (str(tool_id), result if isinstance(result, dict) else {})
            )

        for entity_key, value in candidates:
            entity_id = str(
                value.get("entity_id")
                or value.get("route_id")
                or value.get("equipment_id")
                or value.get("resource_id")
                or value.get("sensor_id")
                or entity_key
            ).strip()
            state_id = str(value.get("state_id") or "").strip() or _stable_id(
                "STATE",
                [
                    tool_id,
                    entity_id,
                    value.get("observed_at") or value.get("updated_at"),
                ],
            )
            states.append(
                {
                    "state_id": state_id,
                    "entity_id": entity_id,
                    "entity_type": value.get("entity_type")
                    or str(tool_id).removesuffix("_status"),
                    "title": entity_id,
                    "status": value.get("status"),
                    "timestamp": value.get("observed_at") or value.get("updated_at"),
                    "received_at": value.get("received_at"),
                    "ttl_seconds": value.get("ttl_seconds"),
                    "confidence": value.get("confidence"),
                    "source": value.get("source") or state_source,
                    "supports": value.get("supports")
                    or value.get("supported_action_ids"),
                    "contradicts": value.get("contradicts")
                    or value.get("contradicted_action_ids"),
                    "target_action_id": value.get("target_action_id"),
                    "review_status": value.get("review_status") or "unverified",
                    "is_stale": bool(value.get("is_stale", False)),
                    "conflicts_with": _safe_list(value.get("conflicts_with")),
                    "topics": [],
                    "risk_signals": dynamic_signals,
                    "score": value.get("confidence"),
                    "provenance": "dynamic_state_layer",
                    "source_metadata": {
                        "tool_id": tool_id,
                        "state_source": state_source,
                    },
                }
            )
    for entity_id, value in _safe_dict(
        tool_payload.get("materialized_current_state")
    ).items():
        if not isinstance(value, dict):
            continue
        states.append(
            {
                "state_id": str(
                    value.get("state_id")
                    or _stable_id("STATE", [entity_id, value.get("observed_at")])
                ),
                "observation_id": value.get("observation_id"),
                "entity_id": str(entity_id),
                "entity_type": value.get("entity_type"),
                "title": str(entity_id),
                "status": value.get("status"),
                "timestamp": value.get("observed_at"),
                "received_at": value.get("received_at"),
                "ttl_seconds": value.get("ttl_seconds"),
                "confidence": value.get("confidence"),
                "source": value.get("source"),
                "source_reliability": value.get("source_reliability"),
                "supports": value.get("supports") or value.get("supported_action_ids"),
                "contradicts": value.get("contradicts")
                or value.get("contradicted_action_ids"),
                "target_action_id": value.get("target_action_id"),
                "review_status": value.get("review_status") or "unverified",
                "is_stale": bool(value.get("is_stale", True)),
                "conflicts_with": _safe_list(value.get("conflicts_with")),
                "superseded_by": value.get("superseded_by"),
                "topics": [str(value.get("entity_type") or "dynamic_state")],
                "risk_signals": dynamic_signals,
                "score": value.get("confidence"),
                "provenance": "temporal_dynamic_state_materializer",
                "source_metadata": {"observation_id": value.get("observation_id")},
            }
        )
    deduplicated = {item["state_id"]: item for item in states}
    return list(deduplicated.values())


def _visual_records(
    visual_payload: dict[str, Any],
    incident: dict[str, Any] | None,
    *,
    evaluated_at: Any = None,
    freshness_ttl_seconds: float = 300.0,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    """Expose visual JSON as operational observations plus graph provenance."""
    observations = [
        item
        for item in _safe_list(visual_payload.get("observations"))
        if isinstance(item, dict)
    ]
    states: list[dict[str, Any]] = []
    detections: list[dict[str, Any]] = []
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    text = str(
        (incident or {}).get("raw_text")
        or (incident or {}).get("normalized_text")
        or ""
    ).lower()
    negative_fire = any(
        token in text
        for token in (
            "未发现明火",
            "没有明火",
            "无明火",
            "no fire",
            "no flame",
            "not see fire",
        )
    )
    negative_smoke = any(
        token in text
        for token in ("未发现烟", "没有烟", "无烟", "no smoke", "not see smoke")
    )
    for observation in observations:
        observation_id = str(observation.get("observation_id") or "")
        source = _safe_dict(observation.get("source"))
        model = _safe_dict(observation.get("model"))
        summary = _safe_dict(observation.get("summary"))
        status = str(observation.get("status") or "unknown")
        freshness = _visual_freshness(
            source.get("captured_at"),
            evaluated_at=evaluated_at,
            ttl_seconds=freshness_ttl_seconds,
        )
        assurance = _safe_dict(observation.get("assurance"))
        uncertainty = list(dict.fromkeys(
            _safe_list(assurance.get("uncertainty_reasons"))
            + [str(freshness["reason"])]
            if freshness["reason"] != "capture_time_evaluated"
            else _safe_list(assurance.get("uncertainty_reasons"))
        ))
        confidence = max(
            [
                float(value)
                for value in (
                    summary.get("max_fire_confidence"),
                    summary.get("max_smoke_confidence"),
                )
                if isinstance(value, int | float)
            ]
            or [0.0]
        )
        state_id = _stable_id("VSTATE", [observation_id, status])
        states.append(
            {
                "state_id": state_id,
                "observation_id": observation_id,
                "entity_id": observation_id,
                "entity_type": "VisualObservation",
                "title": "Visual observation",
                "status": status,
                "timestamp": source.get("captured_at"),
                "received_at": None,
                "ttl_seconds": freshness_ttl_seconds,
                "confidence": confidence if status in {"ok", "no_detection"} else None,
                "source": "visual_observation_provider",
                "source_sha256": source.get("source_sha256"),
                "model_id": model.get("model_id"),
                "weights_sha256": model.get("weights_sha256"),
                "freshness": freshness["freshness"],
                "freshness_assessable": freshness["freshness_assessable"],
                "staleness_status": freshness["staleness_status"],
                "staleness_seconds": freshness["staleness_seconds"],
                "evaluated_at": freshness["evaluated_at"],
                "uncertainty": uncertainty,
                "supports": ["fire_visual_observation", "smoke_visual_observation"],
                "contradicts": [],
                "review_status": "unverified",
                "is_stale": freshness["is_stale"],
                "conflicts_with": [],
                "topics": ["fire", "smoke", "visual_observation"],
                "risk_signals": [],
                "score": confidence,
                "provenance": "visual_observation_provider",
                "source_metadata": {
                    "observation_id": observation_id,
                    "model_id": model.get("model_id"),
                    "freshness_reason": freshness["reason"],
                },
                "observation": observation,
            }
        )
        nodes.append(
            {
                "node_id": observation_id,
                "node_type": "VisualObservation",
                "provenance": "visual_observation_provider",
            }
        )
        for detection in _safe_list(observation.get("detections")):
            if not isinstance(detection, dict):
                continue
            detection_id = str(detection.get("detection_id") or "")
            visual_detection_id = _stable_id("VDET", [observation_id, detection_id])
            detections.append(
                {
                    "detection_id": visual_detection_id,
                    "observation_id": observation_id,
                    "entity_type": "FireVisualDetection"
                    if detection.get("label") == "fire"
                    else "SmokeVisualDetection",
                    **detection,
                    "provenance": {
                        "source_sha256": source.get("source_sha256"),
                        "model_id": model.get("model_id"),
                        "weights_sha256": model.get("weights_sha256"),
                    },
                }
            )
            nodes.append(
                {
                    "node_id": visual_detection_id,
                    "node_type": "FireVisualDetection"
                    if detection.get("label") == "fire"
                    else "SmokeVisualDetection",
                    "provenance": "visual_observation_provider",
                }
            )
            edges.append(
                {
                    "edge_id": _stable_id(
                        "VEDGE", [observation_id, visual_detection_id, "OBSERVED_IN"]
                    ),
                    "source": visual_detection_id,
                    "relation": "OBSERVED_IN",
                    "target": observation_id,
                }
            )
        edges.append(
            {
                "edge_id": _stable_id(
                    "VEDGE", [observation_id, model.get("model_id"), "PRODUCED_BY"]
                ),
                "source": observation_id,
                "relation": "PRODUCED_BY",
                "target": model.get("model_id"),
            }
        )
        if summary.get("fire_state") == "detected" and negative_fire:
            conflicts.append(
                {
                    "conflict_id": _stable_id(
                        "CONFLICT", [observation_id, "fire", "text_negative"]
                    ),
                    "conflict_type": "text_visual_observation_conflict",
                    "participants": [
                        _stable_id("INCIDENT", [text, "fire_negative"]),
                        observation_id,
                    ],
                    "resolution": "unresolved",
                    "requires_downstream_assurance": True,
                }
            )
        if summary.get("smoke_state") == "detected" and negative_smoke:
            conflicts.append(
                {
                    "conflict_id": _stable_id(
                        "CONFLICT", [observation_id, "smoke", "text_negative"]
                    ),
                    "conflict_type": "text_visual_observation_conflict",
                    "participants": [
                        _stable_id("INCIDENT", [text, "smoke_negative"]),
                        observation_id,
                    ],
                    "resolution": "unresolved",
                    "requires_downstream_assurance": True,
                }
            )
    return states, detections, nodes, edges, conflicts


def build_evidence_registry(
    *,
    rule_matches: dict[str, Any] | None = None,
    evidence_results: dict[str, Any] | None = None,
    tool_results: dict[str, Any] | None = None,
    incident: dict[str, Any] | None = None,
    visual_observations: dict[str, Any] | None = None,
    evaluated_at: Any = None,
    freshness_ttl_seconds: float = 300.0,
) -> dict[str, Any]:
    """Index retrieved rules, chunks, triples, graph paths, documents and states."""
    from fire_agent_demo.runtime.stages.context.rules.atomic import adapt_legacy_rule
    from fire_agent_demo.runtime.stages.context.rules.applicability import (
        evaluate_rule_applicability,
    )

    source_chunk_lookup = {
        str(item.get("chunk_id") or item.get("evidence_id") or ""): item
        for item in _safe_list(_safe_dict(evidence_results).get("matches"))
        if isinstance(item, dict)
    }
    rules = []
    for idx, item in enumerate(_safe_list(_safe_dict(rule_matches).get("matches"))):
        if not isinstance(item, dict):
            continue
        rule_id = str(item.get("rule_id") or item.get("id") or "").strip()
        if not rule_id:
            continue
        source_chunk_id = str(
            item.get("source_chunk_id")
            or _safe_dict(item.get("source")).get("source_chunk_id")
            or ""
        )
        atomic_rule = adapt_legacy_rule(
            item,
            source_chunk=source_chunk_lookup.get(source_chunk_id),
        )
        applicability = evaluate_rule_applicability(
            atomic_rule,
            incident or {},
        )
        rules.append(
            {
                "rule_id": rule_id,
                "title": item.get("title") or item.get("name"),
                "topics": _safe_list(item.get("topics") or item.get("evidence_topics")),
                "risk_signals": _safe_list(item.get("risk_signals")),
                "score": item.get("score"),
                "authority": item.get("authority")
                or _safe_dict(item.get("source")).get("authority"),
                "review_status": item.get("review_status") or "unreviewed",
                "source_hash": item.get("source_hash"),
                "source_chunk_id": source_chunk_id,
                "text": item.get("text")
                or item.get("rule_statement")
                or item.get("statement"),
                "claim": item.get("claim")
                or item.get("rule_statement")
                or item.get("statement"),
                "supports": item.get("supports") or item.get("supported_action_ids"),
                "contradicts": item.get("contradicts")
                or item.get("contradicted_action_ids"),
                "stance": item.get("stance"),
                "target_action_id": item.get("target_action_id"),
                "authority_score": item.get("authority_score"),
                "effective_date": item.get("effective_date"),
                "expired": item.get("expired"),
                "conflict_status": item.get("conflict_status"),
                "atomic_rule": atomic_rule,
                "applicability": applicability,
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
                "text": item.get("text") or item.get("content"),
                "topics": _safe_list(item.get("topics") or item.get("evidence_topics")),
                "risk_signals": _safe_list(item.get("risk_signals")),
                "score": item.get("score") or item.get("retrieval_score"),
                "score_breakdown": {
                    key: item.get(key)
                    for key in (
                        "keyword_score",
                        "sparse_score",
                        "dense_score",
                        "vector_score",
                        "kg_score",
                        "graph_score",
                        "reranker_score",
                    )
                    if item.get(key) is not None
                },
                "source_type": item.get("source_type") or item.get("category"),
                "review_status": item.get("review_status") or "unreviewed",
                "authority": item.get("authority"),
                "timestamp": item.get("timestamp") or item.get("access_date"),
                "freshness": item.get("freshness"),
                "source_hash": item.get("source_hash") or item.get("content_sha256"),
                "contradiction_group": item.get("contradiction_group"),
                "claim": item.get("claim") or item.get("evidence_claim"),
                "supports": item.get("supports") or item.get("supported_action_ids"),
                "contradicts": item.get("contradicts")
                or item.get("contradicted_action_ids"),
                "stance": item.get("stance") or item.get("entailment_status"),
                "relation": item.get("relation"),
                "target_action_id": item.get("target_action_id"),
                "authority_score": item.get("authority_score"),
                "provenance": "knowledge_evidence_layer",
                "source_metadata": {
                    "source_id": item.get("source_id"),
                    "rank": idx,
                },
            }
        )

    tool_payload = _safe_dict(tool_results)
    states = _state_records(tool_payload)
    visual_states, visual_detections, visual_nodes, visual_edges, visual_conflicts = (
        _visual_records(
            _safe_dict(visual_observations),
            incident,
            evaluated_at=evaluated_at,
            freshness_ttl_seconds=freshness_ttl_seconds,
        )
    )
    states.extend(visual_states)

    triple_matches = [
        item
        for item in _safe_list(_safe_dict(evidence_results).get("triple_matches"))
        if isinstance(item, dict) and item.get("triple_id")
    ]
    triples = [
        {
            "triple_id": str(item["triple_id"]),
            "source_chunk_id": item.get("source_chunk_id"),
            "linked_chunk_ids": _safe_list(item.get("linked_chunk_ids")),
            "subject": item.get("subject"),
            "relation": item.get("relation"),
            "object": item.get("object"),
            "supports": item.get("supports") or item.get("supported_action_ids"),
            "contradicts": item.get("contradicts")
            or item.get("contradicted_action_ids"),
            "target_action_id": item.get("target_action_id"),
            "score": item.get("score"),
            "review_status": item.get("review_status") or "unreviewed",
            "provenance": "knowledge_evidence_layer",
        }
        for item in triple_matches
    ]

    rules = list({item["rule_id"]: item for item in rules}.values())
    evidence = list({item["evidence_id"]: item for item in evidence}.values())
    triples = list({item["triple_id"]: item for item in triples}.values())

    graph_paths: list[dict[str, Any]] = []
    for item in _safe_list(_safe_dict(evidence_results).get("matches")):
        if not isinstance(item, dict):
            continue
        chunk_id = str(item.get("chunk_id") or "")
        for path in _safe_list(item.get("graph_paths")):
            if isinstance(path, dict) and chunk_id:
                graph_paths.append(_graph_path_record(path, chunk_id))
    graph_paths = list({item["graph_path_id"]: item for item in graph_paths}.values())

    source_documents: dict[str, dict[str, Any]] = {}
    for item in rules + evidence:
        source_id = _source_document_id(item.get("source_metadata", {}) | item)
        if not source_id:
            continue
        source_documents[source_id] = {
            "source_document_id": source_id,
            "source_type": item.get("source_type"),
            "authority": item.get("authority"),
            "review_status": item.get("review_status"),
            "source_hash": item.get("source_hash"),
            "provenance": item.get("provenance"),
        }

    visual_source_documents = [
        {
            "source_document_id": str(item.get("observation_id")),
            "source_type": "ImageSource",
            "authority": "operational_observation",
            "review_status": "unverified",
            "source_hash": _safe_dict(item.get("source")).get("source_sha256"),
            "provenance": "visual_observation_provider",
        }
        for item in _safe_list(_safe_dict(visual_observations).get("observations"))
        if isinstance(item, dict) and item.get("observation_id")
    ]
    source_documents.update(
        {item["source_document_id"]: item for item in visual_source_documents}
    )

    return {
        "schema": "evidence_registry_v2",
        "schema_version": "evidence-registry-v2",
        "rules": rules,
        "evidence": evidence,
        "triples": triples,
        "graph_paths": graph_paths,
        "graph_nodes": visual_nodes,
        "graph_edges": visual_edges,
        # ESCP owns and may rebuild the action-support graph below. Keep
        # operational-observation provenance in a separate immutable view so
        # it cannot be discarded when action support is rebound.
        "operational_graph_nodes": visual_nodes,
        "operational_graph_edges": visual_edges,
        "source_documents": list(source_documents.values()),
        "states": states,
        "visual_observations": [
            item
            for item in _safe_list(_safe_dict(visual_observations).get("observations"))
            if isinstance(item, dict)
        ],
        "visual_detections": visual_detections,
        "conflicts": visual_conflicts,
        "incident_facts": [
            {
                "fact_id": _stable_id("FACT", [field, value]),
                "field": field,
                "value": value,
                "source": "deterministic_incident_parser",
                "confidence": 1.0,
                "authoritative": True,
            }
            for field, value in sorted((incident or {}).items())
            if value not in (None, "", [], {})
        ],
        "rule_ids": [item["rule_id"] for item in rules],
        "evidence_ids": [item["evidence_id"] for item in evidence],
        "triple_ids": [item["triple_id"] for item in triples],
        "graph_path_ids": [item["graph_path_id"] for item in graph_paths],
        "graph_node_ids": [item.get("node_id") for item in visual_nodes],
        "graph_edge_ids": [item.get("edge_id") for item in visual_edges],
        "operational_graph_node_ids": [item.get("node_id") for item in visual_nodes],
        "operational_graph_edge_ids": [item.get("edge_id") for item in visual_edges],
        "source_document_ids": list(source_documents),
        "state_ids": [item["state_id"] for item in states],
        "visual_observation_ids": [
            item.get("observation_id") for item in visual_states
        ],
        "visual_detection_ids": [
            item.get("detection_id") for item in visual_detections
        ],
        "evidence_critic": _safe_dict(
            _safe_dict(evidence_results).get("evidence_critic")
        ),
    }


def select_supports_for_action(
    *,
    action: dict[str, Any],
    registry: dict[str, Any],
    risk_signals: list[str] | None = None,
) -> dict[str, list[str]]:
    """Select action-specific supports from the registry (no blanket binding)."""
    signals = set(
        str(s) for s in (risk_signals or []) + _safe_list(action.get("risk_signals"))
    )
    action_id = str(action.get("action_id") or action.get("id") or "").lower()
    text_blob = " ".join(
        str(action.get(key) or "")
        for key in ("text", "description", "title", "rationale", "action_id")
    ).lower()
    topics = {str(t).lower() for t in _safe_list(action.get("evidence_topics"))}
    tokens = {tok for tok in action_id.replace("-", "_").split("_") if len(tok) > 2}
    tokens.update(
        tok
        for tok in text_blob.replace("，", " ").replace(",", " ").split()
        if len(tok) > 1
    )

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
        elif any(
            tok in sid_l
            for tok in ("route", "sensor", "occupancy", "equipment", "resource")
        ):
            if any(
                tok in action_id or tok in text_blob
                for tok in (
                    "route",
                    "sensor",
                    "smoke",
                    "occupancy",
                    "stale",
                    "rescue",
                    "equipment",
                    "resource",
                    "confirm",
                )
            ):
                state_ids.append(state_id)

    # If metadata is sparse but retrieval returned assets, attach the single
    # highest-ranked overlapping asset only (still not blanket top-k to all).
    rule_ids = [rid for _, rid in scored_rules[:2]]
    evidence_ids = [eid for _, eid in scored_evidence[:2]]
    if not rule_ids and _safe_list(registry.get("rules")) and scored_rules == []:
        # weak fallback: only when action text shares commercial/fire domain terms
        if any(
            tok in text_blob
            for tok in (
                "火",
                "烟",
                "救援",
                "疏散",
                "电气",
                "确认",
                "fire",
                "smoke",
                "rescue",
            )
        ):
            top = _safe_list(registry.get("rules"))[0]
            if isinstance(top, dict) and top.get("rule_id"):
                rule_ids = [str(top["rule_id"])]
    if not evidence_ids and _safe_list(registry.get("evidence")):
        if any(
            tok in text_blob
            for tok in (
                "火",
                "烟",
                "救援",
                "疏散",
                "电气",
                "确认",
                "fire",
                "smoke",
                "rescue",
            )
        ):
            top = _safe_list(registry.get("evidence"))[0]
            if isinstance(top, dict) and top.get("evidence_id"):
                evidence_ids = [str(top["evidence_id"])]

    evidence_id_set = set(evidence_ids)
    triple_ids = []
    for item in _safe_list(registry.get("triples")):
        if not isinstance(item, dict) or not item.get("triple_id"):
            continue
        linked = {str(item.get("source_chunk_id") or "")} | {
            str(value) for value in _safe_list(item.get("linked_chunk_ids"))
        }
        triple_text = " ".join(
            str(item.get(key) or "") for key in ("subject", "relation", "object")
        ).lower()
        if linked & evidence_id_set or any(token in triple_text for token in tokens):
            if item.get("review_status") not in {"rejected", "poisoned"}:
                triple_ids.append(str(item["triple_id"]))

    graph_path_ids = []
    for item in _safe_list(registry.get("graph_paths")):
        if not isinstance(item, dict) or not item.get("graph_path_id"):
            continue
        chunks = {str(value) for value in _safe_list(item.get("supporting_chunk_ids"))}
        nodes = {str(value).lower() for value in _safe_list(item.get("node_ids"))}
        endpoint_match = action_id in nodes or any(
            token in " ".join(nodes) for token in tokens
        )
        if (
            (chunks & evidence_id_set or endpoint_match)
            and not item.get("contradictory")
            and not item.get("prohibited")
        ):
            graph_path_ids.append(str(item["graph_path_id"]))

    return {
        "supporting_rule_ids": list(dict.fromkeys(rule_ids))[:3],
        "supporting_evidence_chunk_ids": list(dict.fromkeys(evidence_ids))[:3],
        "supporting_triple_ids": list(dict.fromkeys(triple_ids))[:3],
        "supporting_graph_path_ids": list(dict.fromkeys(graph_path_ids))[:3],
        "supporting_state_ids": list(dict.fromkeys(state_ids))[:3],
    }
