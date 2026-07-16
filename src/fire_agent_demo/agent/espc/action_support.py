"""Round-aware action support rebinding and Action-centered proof graph."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from typing import Any

from fire_agent_demo.agent.espc.entailment import DeterministicEntailmentProvider
from fire_agent_demo.retrieval.typed_graph import EDGE_TYPES, NODE_TYPES, TypedEvidenceGraph


SUPPORT_FIELDS = (
    "supporting_rule_ids", "supporting_evidence_chunk_ids", "supporting_triple_ids",
    "supporting_graph_path_ids", "supporting_state_ids",
)


def _records(registry: dict[str, Any], key: str, id_key: str) -> list[tuple[str, dict[str, Any]]]:
    return [
        (str(item[id_key]), item) for item in registry.get(key, [])
        if isinstance(item, dict) and item.get(id_key)
        and item.get("review_status") not in {"rejected", "invalid", "poisoned"}
        and not item.get("superseded_by")
        and not (key == "states" and (item.get("is_stale") or item.get("unresolved_conflict") or item.get("conflicts_with")))
    ]


def _is_critical(action: dict[str, Any]) -> bool:
    return bool(action.get("critical") or action.get("safety_critical") or action.get("high_risk"))


def _score(action: dict[str, Any], record: dict[str, Any], kind: str) -> tuple[int, float, str]:
    result = DeterministicEntailmentProvider().evaluate(action, record, support_kind=kind)
    order = {"supports": 3, "mentions": 1, "unknown": 0, "contradicts": -10}[result["entailment_status"]]
    return order, float(result["entailment_confidence"]), str(result["entailment_status"])


def _path_id(payload: Any) -> str:
    return "PATH_" + hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:16].upper()


def _edge_record(graph: TypedEvidenceGraph, edge_id: str) -> dict[str, Any]:
    edge = graph.edges[edge_id]
    return {
        "edge_id": edge.edge_id, "source_id": edge.source_id, "target_id": edge.target_id,
        "edge_type": edge.edge_type, "confidence": edge.confidence,
        "supporting_chunk_ids": list(edge.supporting_chunk_ids),
    }


def build_action_centered_graph(action_catalog: list[dict[str, Any]], registry: dict[str, Any]) -> dict[str, Any]:
    graph = TypedEvidenceGraph()
    for fact in registry.get("incident_facts", []):
        if isinstance(fact, dict) and fact.get("fact_id"):
            graph.add_node(str(fact["fact_id"]), "IncidentFact", field=fact.get("field"), value=fact.get("value"))
    for identifier, record in _records(registry, "rules", "rule_id"):
        graph.add_node(identifier, "Rule", authority=record.get("authority"), review_status=record.get("review_status"))
    for identifier, record in _records(registry, "evidence", "evidence_id"):
        graph.add_node(identifier, "EvidenceChunk", authority=record.get("authority"), review_status=record.get("review_status"))
    for identifier, record in _records(registry, "states", "state_id"):
        graph.add_node(identifier, "DynamicState", freshness=record.get("freshness"), review_status=record.get("review_status"))
    for document in registry.get("source_documents", []):
        if isinstance(document, dict) and document.get("source_document_id"):
            graph.add_node(str(document["source_document_id"]), "SourceDocument", review_status=document.get("review_status"))

    paths: list[dict[str, Any]] = []
    for action in action_catalog:
        action_id = str(action.get("action_id") or "")
        if not action_id:
            continue
        action_node = action_id if action_id.startswith("ACTION_") else f"ACTION_{action_id}"
        graph.add_node(action_node, "Action", action_id=action_id, critical=_is_critical(action))
        precondition_nodes: list[str] = []
        for index, precondition in enumerate(action.get("preconditions", [])):
            payload = precondition if isinstance(precondition, dict) else {"id": str(precondition)}
            pre_id = "PRECONDITION_" + hashlib.sha256(json.dumps([action_id, index, payload], sort_keys=True, default=str).encode()).hexdigest()[:16].upper()
            graph.add_node(pre_id, "Precondition", action_id=action_id, definition=payload)
            graph.add_edge(pre_id, action_node, "requires", confidence=1.0)
            precondition_nodes.append(pre_id)

        bindings = (
            ("supporting_rule_ids", "Rule", "supports"),
            ("supporting_evidence_chunk_ids", "EvidenceChunk", "supports"),
            ("supporting_state_ids", "DynamicState", "satisfies"),
        )
        for field, node_type, positive_edge in bindings:
            for support_id in action.get(field, []):
                support_id = str(support_id)
                if support_id not in graph.nodes or graph.nodes[support_id].node_type != node_type:
                    continue
                record_key = {"Rule": "rules", "EvidenceChunk": "evidence", "DynamicState": "states"}[node_type]
                id_key = {"Rule": "rule_id", "EvidenceChunk": "evidence_id", "DynamicState": "state_id"}[node_type]
                lookup = dict(_records(registry, record_key, id_key))
                record = lookup.get(support_id, {})
                entailment = DeterministicEntailmentProvider().evaluate(action, record, support_kind={"Rule": "rule", "EvidenceChunk": "evidence", "DynamicState": "state"}[node_type])
                contradictory = entailment["entailment_status"] == "contradicts"
                edge_type = "contradicts" if contradictory else positive_edge
                target = precondition_nodes[0] if node_type == "DynamicState" and precondition_nodes else action_node
                authority = float(record.get("authority_score") or (1.0 if record.get("authority") else 0.5))
                review = 1.0 if record.get("review_status") in {"approved", "reviewed", "verified"} else 0.5
                freshness = float(record.get("freshness") if record.get("freshness") is not None else (0.0 if record.get("is_stale") else 1.0))
                edge_confidence = float(entailment.get("entailment_confidence") or 0.0) * authority * review * freshness
                first_edge = graph.add_edge(support_id, target, edge_type, confidence=edge_confidence, supporting_chunk_ids=[support_id] if node_type == "EvidenceChunk" else [])
                edge_ids = [first_edge]
                node_ids = [support_id, target]
                if target != action_node:
                    next_edges = [item for item in graph.adjacency[target] if graph.edges[item].target_id == action_node]
                    if next_edges:
                        edge_ids.append(next_edges[0]); node_ids.append(action_node)
                confidence = edge_confidence * (0.9 ** max(0, len(edge_ids) - 1))
                chunks = [support_id] if node_type == "EvidenceChunk" else []
                path = {
                    "action_id": action_id, "start_node_id": support_id, "end_node_id": action_node,
                    "node_ids": node_ids, "edge_ids": edge_ids,
                    "edge_types": [graph.edges[item].edge_type for item in edge_ids],
                    "supporting_chunk_ids": chunks, "path_confidence": round(confidence, 6),
                    "path_status": "contradicted" if contradictory else ("verified" if confidence >= 0.5 else "partial"),
                }
                path["graph_path_id"] = _path_id(path)
                paths.append(path)

    nodes = [
        {"node_id": item.node_id, "node_type": item.node_type, **item.attributes}
        for item in sorted(graph.nodes.values(), key=lambda value: value.node_id)
    ]
    edges = [_edge_record(graph, item) for item in sorted(graph.edges)]
    return {
        "graph_nodes": nodes, "graph_edges": edges, "graph_paths": paths,
        "graph_node_ids": [item["node_id"] for item in nodes],
        "graph_edge_ids": [item["edge_id"] for item in edges],
        "graph_path_ids": [item["graph_path_id"] for item in paths],
        "graph_fingerprint": graph.fingerprint(),
        "graph_schema": {"node_types": sorted(NODE_TYPES), "edge_types": sorted(EDGE_TYPES)},
    }


def rebind_action_supports(
    action_catalog: list[dict[str, Any]],
    evidence_registry: dict[str, Any],
    incident: dict[str, Any],
    risk_signals: list[str] | None,
    formal_mode: bool,
) -> dict[str, Any]:
    """Recompute all action support IDs from the current registry."""
    del incident, risk_signals  # inputs are retained for the stable public boundary
    round_number = int(evidence_registry.get("binding_round") or 0) + 1
    collections = (
        ("supporting_rule_ids", "rules", "rule_id", "rule"),
        ("supporting_evidence_chunk_ids", "evidence", "evidence_id", "evidence"),
        ("supporting_state_ids", "states", "state_id", "state"),
        ("supporting_triple_ids", "triples", "triple_id", "triple"),
    )
    rebound: list[dict[str, Any]] = []
    diffs: list[dict[str, Any]] = []
    for source in action_catalog:
        action = deepcopy(source)
        old = {field: list(map(str, action.get(field, []))) for field in SUPPORT_FIELDS}
        statuses: list[str] = []
        confidences: list[float] = []
        fallback_used = False
        for field, collection, id_key, kind in collections:
            ranked = []
            for identifier, record in _records(evidence_registry, collection, id_key):
                order, confidence, status = _score(action, record, kind)
                if status == "contradicts":
                    statuses.append(status)
                    continue
                if status == "supports":
                    ranked.append((order, confidence, identifier))
                    statuses.append(status); confidences.append(confidence)
                elif status == "mentions" and not formal_mode and not _is_critical(action):
                    ranked.append((order, confidence, identifier))
                    statuses.append(status); confidences.append(confidence); fallback_used = True
            ranked.sort(key=lambda item: (-item[0], -item[1], item[2]))
            action[field] = [item[2] for item in ranked[:3]]
        action["supporting_graph_path_ids"] = []
        action.update({
            "binding_reason": "explicit_or_structured_semantic_relation" if "supports" in statuses else ("metadata_sparse_fallback" if fallback_used else "no_valid_action_specific_support"),
            "binding_confidence": round(max(confidences, default=0.0), 6),
            "fallback_used": fallback_used,
            "binding_round": round_number,
        })
        rebound.append(action)
        diffs.append({
            "action_id": action.get("action_id"), "binding_round": round_number,
            "added": {field: sorted(set(action.get(field, [])) - set(old[field])) for field in SUPPORT_FIELDS},
            "removed": {field: sorted(set(old[field]) - set(action.get(field, []))) for field in SUPPORT_FIELDS},
        })

    graph_payload = build_action_centered_graph(rebound, evidence_registry)
    evidence_registry.update(graph_payload)
    path_by_action: dict[str, list[str]] = {}
    for path in graph_payload["graph_paths"]:
        if path.get("path_status") != "contradicted":
            path_by_action.setdefault(str(path["action_id"]), []).append(str(path["graph_path_id"]))
    for action in rebound:
        action["supporting_graph_path_ids"] = path_by_action.get(str(action.get("action_id")), [])[:3]
    for diff, action in zip(diffs, rebound):
        diff["added"]["supporting_graph_path_ids"] = sorted(set(action["supporting_graph_path_ids"]) - set(diff.get("old_paths", [])))
    evidence_registry["binding_round"] = round_number
    evidence_registry.setdefault("support_binding_history", []).append({"binding_round": round_number, "diffs": diffs})
    return {"action_catalog": rebound, "binding_diffs": diffs, "binding_round": round_number, "evidence_registry": evidence_registry}


__all__ = ["SUPPORT_FIELDS", "build_action_centered_graph", "rebind_action_supports"]
