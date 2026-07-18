"""Incident/risk-aware support rebinding and action-centered proof graph."""

from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from typing import Any

from fire_agent_demo.runtime.stages.decision.escp.entailment import DeterministicEntailmentProvider
from fire_agent_demo.runtime.stages.context.evidence.retrieval.typed_graph import (
    EDGE_TYPES,
    MAX_ENTITY_NEIGHBORS,
    NEGATIVE_PROOF_EDGES,
    NODE_TYPES,
    TypedEvidenceGraph,
    validate_typed_graph_schema,
)


SUPPORT_FIELDS = (
    "supporting_rule_ids", "supporting_evidence_chunk_ids", "supporting_triple_ids",
    "supporting_graph_path_ids", "supporting_state_ids",
)
HARD_REJECTED_REVIEW = frozenset({"rejected", "invalid", "poisoned"})
NORMAL_REVIEW = frozenset({"", "approved", "reviewed", "verified", "unreviewed", "unverified", "candidate"})
GENERIC_TERMS = frozenset({
    "fire", "smoke", "safety", "incident", "emergency", "risk", "action",
    "evidence", "support", "alarm", "building",
})
DOMAIN_TERMS = {
    "power": frozenset({"power", "electrical", "electric", "electricity", "isolation", "cutoff", "energized"}),
    "rescue": frozenset({"rescue", "trapped", "occupancy", "occupant", "search", "medical", "people"}),
    "evacuation": frozenset({"evacuation", "evacuate", "route", "exit", "egress", "corridor"}),
    "smoke": frozenset({"smoke", "respiratory", "scba", "visibility", "ventilation"}),
    "hazmat": frozenset({"hazmat", "chemical", "gas", "toxic", "spill", "explosion"}),
    "confirmation": frozenset({"confirm", "confirmation", "human", "approval", "authorize"}),
}


def _tokens(value: Any) -> set[str]:
    if isinstance(value, dict):
        value = " ".join(f"{key} {item}" for key, item in value.items() if item not in (None, "", [], {}))
    elif isinstance(value, (list, tuple, set)):
        value = " ".join(str(item) for item in value)
    return {
        item for item in re.findall(r"[a-z][a-z0-9_]+|[\u4e00-\u9fff]{2,}", str(value).lower())
        if len(item) > 1
    }


def _domains(tokens: set[str]) -> set[str]:
    return {name for name, terms in DOMAIN_TERMS.items() if tokens & terms}


def _alignment(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    direct = len(left & right) / max(1, min(len(left), len(right), 6))
    domain = 1.0 if _domains(left) & _domains(right) else 0.0
    return round(min(1.0, max(direct, domain)), 6)


def _records(
    registry: dict[str, Any],
    key: str,
    id_key: str,
    *,
    use_review_status: bool = True,
    include_unsafe_state: bool = False,
) -> list[tuple[str, dict[str, Any]]]:
    records = []
    for item in registry.get(key, []):
        if not isinstance(item, dict) or not item.get(id_key):
            continue
        review = str(item.get("review_status") or "").lower()
        if review in HARD_REJECTED_REVIEW:
            continue
        if use_review_status and review not in NORMAL_REVIEW:
            continue
        if item.get("superseded_by"):
            continue
        if key == "states" and not include_unsafe_state and (
            item.get("is_stale") or item.get("unresolved_conflict") or item.get("conflicts_with")
        ):
            continue
        records.append((str(item[id_key]), item))
    return records


def _is_critical(action: dict[str, Any]) -> bool:
    return bool(action.get("critical") or action.get("safety_critical") or action.get("high_risk"))


def _path_id(payload: Any) -> str:
    return "PATH_" + hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:16].upper()


def _stable_id(prefix: str, payload: Any) -> str:
    digest = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:16].upper()
    return f"{prefix}_{digest}"


def _authority_score(record: dict[str, Any], *, enabled: bool) -> float:
    if not enabled:
        return 0.5
    if record.get("authority_score") is not None:
        return max(0.0, min(1.0, float(record["authority_score"])))
    authority = str(record.get("authority") or record.get("source_authority") or "").lower()
    if not authority:
        return 0.35
    if any(item in authority for item in ("statute", "regulation", "fire_code", "government", "official")):
        return 1.0
    if any(item in authority for item in ("standard", "sop", "reviewed", "professional")):
        return 0.8
    if any(item in authority for item in ("blog", "social", "anonymous", "self_claimed")):
        return 0.15
    return 0.6


def _review_score(record: dict[str, Any], *, enabled: bool) -> float:
    if not enabled:
        return 0.5
    return {
        "approved": 1.0, "verified": 1.0, "reviewed": 0.9,
        "candidate": 0.55, "unreviewed": 0.45, "unverified": 0.4, "": 0.35,
    }.get(str(record.get("review_status") or "").lower(), 0.0)


def _freshness_score(record: dict[str, Any]) -> float:
    if record.get("is_stale") or record.get("expired"):
        return 0.0
    value = record.get("freshness")
    if isinstance(value, (int, float)):
        return max(0.0, min(1.0, float(value)))
    return 1.0


def _binding_candidate(
    action: dict[str, Any],
    record: dict[str, Any],
    kind: str,
    *,
    identifier: str,
    incident_tokens: set[str],
    risk_tokens: set[str],
    use_review_status: bool,
    use_source_authority: bool,
    authority_weighting_enabled: bool,
    binding_round: int,
) -> dict[str, Any]:
    entailment = DeterministicEntailmentProvider().evaluate(action, record, support_kind=kind)
    status = str(entailment["entailment_status"])
    action_tokens = _tokens({
        "action_id": action.get("action_id"), "title": action.get("title"),
        "description": action.get("description"), "required_claim": action.get("required_claim"),
    })
    record_tokens = _tokens({
        "title": record.get("title"), "text": record.get("text"), "claim": record.get("claim"),
        "topics": record.get("topics"), "risk_signals": record.get("risk_signals"),
        "subject": record.get("subject"), "relation": record.get("relation"),
        "object": record.get("object"), "entity_id": record.get("entity_id"),
    })
    required_topics = _tokens(action.get("required_evidence_topics") or action.get("evidence_topics") or [])
    precondition_tokens = _tokens(action.get("preconditions") or [])
    record_risk_tokens = _tokens(record.get("risk_signals") or []) | record_tokens
    incident_alignment = _alignment(incident_tokens, record_tokens)
    risk_alignment = _alignment(risk_tokens, record_risk_tokens)
    topic_alignment = _alignment(required_topics, _tokens(record.get("topics") or []) | record_tokens)
    precondition_alignment = _alignment(precondition_tokens, record_tokens)
    authority = _authority_score(record, enabled=use_source_authority)
    review = _review_score(record, enabled=use_review_status)
    freshness = _freshness_score(record)
    provenance = 1.0 if record.get("provenance") or record.get("source_hash") or record.get("source_metadata") else 0.0
    contradiction_penalty = 2.0 if status == "contradicts" else 0.0
    stale_penalty = 1.0 if record.get("is_stale") or record.get("expired") else 0.0
    conflict_penalty = 1.0 if record.get("unresolved_conflict") or record.get("conflicts_with") or record.get("conflict_status") == "unresolved" else 0.0
    meaningful = record_tokens - GENERIC_TERMS
    specialized = bool(required_topics or precondition_tokens or _domains(action_tokens) - {"smoke"})
    specialized_alignment = bool(
        topic_alignment >= 0.5 or precondition_alignment >= 0.5
        or (_domains(action_tokens) & _domains(record_tokens) & (_domains(incident_tokens) | _domains(risk_tokens)))
    )
    generic_term_penalty = 0.45 if specialized and status != "supports" and not specialized_alignment and not meaningful else 0.0
    entailment_score = float(entailment.get("entailment_confidence") or 0.0)
    final = (
        0.35 * entailment_score
        + 0.12 * incident_alignment
        + 0.15 * risk_alignment
        + 0.15 * topic_alignment
        + 0.10 * precondition_alignment
        + (0.05 * authority if authority_weighting_enabled else 0.0)
        + 0.03 * review
        + 0.03 * freshness
        + 0.02 * provenance
        - contradiction_penalty
        - stale_penalty
        - conflict_penalty
        - generic_term_penalty
    )
    reasons = [str(entailment.get("reason") or "")]
    for name, value in (
        ("incident_aligned", incident_alignment), ("risk_aligned", risk_alignment),
        ("required_topic_aligned", topic_alignment), ("precondition_aligned", precondition_alignment),
        ("authoritative_source", authority if use_source_authority else 0.0),
        ("fresh_resource", freshness), ("provenance_present", provenance),
    ):
        if value >= 0.5:
            reasons.append(name)
    for name, value in (
        ("contradiction_penalty", contradiction_penalty), ("stale_penalty", stale_penalty),
        ("conflict_penalty", conflict_penalty), ("generic_term_penalty", generic_term_penalty),
    ):
        if value:
            reasons.append(name)
    eligible = status == "supports" and final >= 0.40
    if status == "mentions" and not _is_critical(action) and final >= 0.30:
        eligible = not specialized or specialized_alignment
    return {
        "support_id": identifier,
        "support_kind": kind,
        "action_id": str(action.get("action_id") or ""),
        "entailment_status": status,
        "entailment_score": round(entailment_score, 6),
        "incident_alignment": incident_alignment,
        "risk_alignment": risk_alignment,
        "topic_alignment": topic_alignment,
        "precondition_alignment": precondition_alignment,
        "authority_score": round(authority, 6),
        "review_status_score": round(review, 6),
        "freshness_score": round(freshness, 6),
        "provenance_score": round(provenance, 6),
        "contradiction_penalty": contradiction_penalty,
        "stale_penalty": stale_penalty,
        "conflict_penalty": conflict_penalty,
        "generic_term_penalty": generic_term_penalty,
        "final_binding_score": round(final, 6),
        "binding_reason": [item for item in reasons if item],
        "binding_round": binding_round,
        "eligible": eligible,
    }


def _edge_record(graph: TypedEvidenceGraph, edge_id: str) -> dict[str, Any]:
    edge = graph.edges[edge_id]
    return {
        "edge_id": edge.edge_id, "source_id": edge.source_id, "target_id": edge.target_id,
        "edge_type": edge.edge_type, "confidence": edge.confidence,
        "supporting_chunk_ids": list(edge.supporting_chunk_ids),
    }


def _ensure_edge(
    graph: TypedEvidenceGraph,
    source_id: str,
    target_id: str,
    edge_type: str,
    *,
    confidence: float = 1.0,
    supporting_chunk_ids: list[str] | None = None,
) -> str:
    chunks = tuple(supporting_chunk_ids or ())
    for edge in graph.edges.values():
        if (edge.source_id, edge.target_id, edge.edge_type, edge.supporting_chunk_ids) == (source_id, target_id, edge_type, chunks):
            return edge.edge_id
    return graph.add_edge(
        source_id, target_id, edge_type, confidence=confidence,
        supporting_chunk_ids=list(chunks),
    )


def _path(
    graph: TypedEvidenceGraph,
    *,
    action_id: str,
    node_ids: list[str],
    edge_ids: list[str],
    status: str | None = None,
) -> dict[str, Any]:
    edge_types = [graph.edges[item].edge_type for item in edge_ids]
    confidence = 1.0
    chunks: set[str] = set()
    for edge_id in edge_ids:
        edge = graph.edges[edge_id]
        confidence *= edge.confidence
        chunks.update(edge.supporting_chunk_ids)
    confidence *= 0.9 ** max(0, len(edge_ids) - 1)
    if status is None:
        status = "contradicted" if any(item in NEGATIVE_PROOF_EDGES for item in edge_types) else (
            "verified" if confidence >= 0.5 else "partial"
        )
    payload = {
        "action_id": action_id,
        "start_node_id": node_ids[0],
        "end_node_id": node_ids[-1],
        "node_ids": node_ids,
        "edge_ids": edge_ids,
        "edge_types": edge_types,
        "supporting_chunk_ids": sorted(chunks),
        "path_confidence": round(confidence, 6),
        "path_status": status,
    }
    payload["graph_path_id"] = _path_id(payload)
    return payload


def _record_terms(record: dict[str, Any]) -> set[str]:
    return _tokens({
        "field": record.get("field"), "value": record.get("value"), "title": record.get("title"),
        "text": record.get("text"), "claim": record.get("claim"), "topics": record.get("topics"),
        "risk_signals": record.get("risk_signals"), "subject": record.get("subject"),
        "relation": record.get("relation"), "object": record.get("object"), "entity_id": record.get("entity_id"),
    })


def build_action_centered_graph(
    action_catalog: list[dict[str, Any]],
    registry: dict[str, Any],
    *,
    use_review_status: bool = True,
    use_source_authority: bool = True,
    authority_weighting_enabled: bool = True,
) -> dict[str, Any]:
    """Build bounded typed proof paths ending at the current action/precondition."""
    graph = TypedEvidenceGraph()
    paths: list[dict[str, Any]] = []
    evidence_lookup = dict(_records(registry, "evidence", "evidence_id", use_review_status=use_review_status))
    rule_lookup = dict(_records(registry, "rules", "rule_id", use_review_status=use_review_status))
    state_lookup = dict(_records(registry, "states", "state_id", use_review_status=use_review_status))
    fact_lookup = {
        str(item["fact_id"]): item for item in registry.get("incident_facts", [])
        if isinstance(item, dict) and item.get("fact_id")
    }
    for identifier, record in rule_lookup.items():
        graph.add_node(identifier, "Rule", authority=(record.get("authority") if use_source_authority else None), review_status=record.get("review_status"))
    for identifier, record in evidence_lookup.items():
        graph.add_node(identifier, "EvidenceChunk", authority=(record.get("authority") if use_source_authority else None), review_status=record.get("review_status"))
    for identifier, record in state_lookup.items():
        graph.add_node(identifier, "DynamicState", freshness=record.get("freshness"), review_status=record.get("review_status"))

    # Only add source documents that can be linked to a retained resource.
    source_documents = {
        str(item["source_document_id"]): item for item in registry.get("source_documents", [])
        if isinstance(item, dict) and item.get("source_document_id")
    }
    for identifier, record in {**rule_lookup, **evidence_lookup}.items():
        source_id = str((record.get("source_metadata") or {}).get("source_id") or record.get("source_id") or "")
        if source_id and source_id in source_documents:
            document = source_documents[source_id]
            if source_id not in graph.nodes:
                graph.add_node(source_id, "SourceDocument", review_status=document.get("review_status"))
            _ensure_edge(graph, identifier, source_id, "sourced_from")

    action_nodes: dict[str, str] = {}
    precondition_nodes: dict[str, list[str]] = {}
    precondition_edges: dict[str, str] = {}
    for action in action_catalog:
        action_id = str(action.get("action_id") or "")
        if not action_id:
            continue
        action_node = action_id if action_id.startswith("ACTION_") else f"ACTION_{action_id}"
        action_nodes[action_id] = action_node
        graph.add_node(action_node, "Action", action_id=action_id, critical=_is_critical(action))
        precondition_nodes[action_id] = []
        for index, precondition in enumerate(action.get("preconditions", [])):
            payload = precondition if isinstance(precondition, dict) else {"id": str(precondition)}
            pre_id = _stable_id("PRECONDITION", [action_id, index, payload])
            graph.add_node(pre_id, "Precondition", action_id=action_id, definition=payload)
            edge_id = _ensure_edge(graph, pre_id, action_node, "requires")
            precondition_nodes[action_id].append(pre_id)
            precondition_edges[pre_id] = edge_id

    # Direct Rule/Evidence/State proof edges.
    direct_edges: dict[tuple[str, str], tuple[str, str]] = {}
    for action in action_catalog:
        action_id = str(action.get("action_id") or "")
        action_node = action_nodes.get(action_id)
        if not action_node:
            continue
        bindings = (
            ("supporting_rule_ids", "Rule", rule_lookup, "rule", "supports"),
            ("supporting_evidence_chunk_ids", "EvidenceChunk", evidence_lookup, "evidence", "supports"),
            ("supporting_state_ids", "DynamicState", state_lookup, "state", "satisfies"),
        )
        for field, node_type, lookup, kind, positive_edge in bindings:
            for raw_id in action.get(field, []):
                support_id = str(raw_id)
                record = lookup.get(support_id)
                if not record or support_id not in graph.nodes or graph.nodes[support_id].node_type != node_type:
                    continue
                entailment = DeterministicEntailmentProvider().evaluate(action, record, support_kind=kind)
                contradictory = entailment["entailment_status"] == "contradicts"
                edge_type = "contradicts" if contradictory else positive_edge
                target = precondition_nodes[action_id][0] if node_type == "DynamicState" and precondition_nodes[action_id] else action_node
                confidence = float(entailment.get("entailment_confidence") or 0.0)
                confidence *= _freshness_score(record)
                if use_review_status:
                    confidence *= max(0.5, _review_score(record, enabled=True))
                if use_source_authority and authority_weighting_enabled:
                    confidence *= max(0.5, _authority_score(record, enabled=True))
                chunks = [support_id] if node_type == "EvidenceChunk" else []
                source_chunk = str(record.get("source_chunk_id") or "")
                if source_chunk in evidence_lookup:
                    chunks.append(source_chunk)
                first_edge = _ensure_edge(graph, support_id, target, edge_type, confidence=confidence, supporting_chunk_ids=sorted(set(chunks)))
                node_ids = [support_id, target]
                edge_ids = [first_edge]
                if target != action_node:
                    node_ids.append(action_node)
                    edge_ids.append(precondition_edges[target])
                direct_edges[(support_id, action_id)] = (first_edge, target)
                paths.append(_path(graph, action_id=action_id, node_ids=node_ids, edge_ids=edge_ids))

    # IncidentFact -> Rule/Evidence/State -> Action/Precondition.
    for fact_id, fact in fact_lookup.items():
        fact_terms = _record_terms(fact)
        linked = []
        for support_id, record in {**rule_lookup, **evidence_lookup, **state_lookup}.items():
            if not _alignment(fact_terms, _record_terms(record)):
                continue
            for action_id in action_nodes:
                direct = direct_edges.get((support_id, action_id))
                if not direct:
                    continue
                if fact_id not in graph.nodes:
                    graph.add_node(fact_id, "IncidentFact", field=fact.get("field"), value=fact.get("value"))
                chunk_ids = [support_id] if support_id in evidence_lookup else []
                incident_edge = _ensure_edge(graph, fact_id, support_id, "indicates", confidence=float(fact.get("confidence") or 1.0), supporting_chunk_ids=chunk_ids)
                direct_edge, target = direct
                node_ids = [fact_id, support_id, target]
                edge_ids = [incident_edge, direct_edge]
                if target != action_nodes[action_id]:
                    node_ids.append(action_nodes[action_id])
                    edge_ids.append(precondition_edges[target])
                paths.append(_path(graph, action_id=action_id, node_ids=node_ids, edge_ids=edge_ids))
                linked.append(support_id)

    # KG entities come from explicit entities and triple subjects/objects. The
    # degree cap and generic-hub marker prevent broad concepts becoming proof.
    entity_labels: dict[str, str] = {}
    entity_generic: dict[str, bool] = {}
    for item in registry.get("entities", []):
        if isinstance(item, dict) and (item.get("entity_id") or item.get("name")):
            label = str(item.get("name") or item.get("label") or item.get("entity_id"))
            entity_id = str(item.get("entity_id") or _stable_id("ENTITY", label))
            entity_labels[entity_id] = label
    for triple in registry.get("triples", []):
        if not isinstance(triple, dict):
            continue
        for value in (triple.get("subject"), triple.get("object")):
            if value not in (None, ""):
                label = str(value)
                entity_labels.setdefault(_stable_id("ENTITY", label.lower()), label)
    for entity_id, label in entity_labels.items():
        terms = _tokens(label)
        generic = not terms or terms <= GENERIC_TERMS
        entity_generic[entity_id] = generic
        graph.add_node(entity_id, "KGEntity", label=label, generic_hub=generic)

    entity_neighbor_count = {entity_id: 0 for entity_id in entity_labels}
    entity_chunk_edges: dict[tuple[str, str], str] = {}
    entity_action_edges: dict[tuple[str, str], str] = {}
    for triple in registry.get("triples", []):
        if not isinstance(triple, dict):
            continue
        linked_chunks = [str(item) for item in ([triple.get("source_chunk_id")] + list(triple.get("linked_chunk_ids") or [])) if item]
        linked_chunks = [item for item in linked_chunks if item in evidence_lookup]
        action_ids = {str(item) for item in (triple.get("supports") or triple.get("supported_action_ids") or [])}
        if triple.get("target_action_id"):
            action_ids.add(str(triple["target_action_id"]))
        for value in (triple.get("subject"), triple.get("object")):
            if value in (None, ""):
                continue
            entity_id = _stable_id("ENTITY", str(value).lower())
            if entity_id not in graph.nodes or entity_generic.get(entity_id):
                continue
            for chunk_id in linked_chunks:
                if entity_neighbor_count[entity_id] >= MAX_ENTITY_NEIGHBORS:
                    break
                edge_id = _ensure_edge(graph, entity_id, chunk_id, "mentions", supporting_chunk_ids=[chunk_id])
                entity_chunk_edges[(entity_id, chunk_id)] = edge_id
                entity_neighbor_count[entity_id] += 1
            for action_id in sorted(action_ids & set(action_nodes)):
                if entity_neighbor_count[entity_id] >= MAX_ENTITY_NEIGHBORS:
                    break
                edge_id = _ensure_edge(graph, entity_id, action_nodes[action_id], "supports", confidence=float(triple.get("score") or 0.7), supporting_chunk_ids=linked_chunks)
                entity_action_edges[(entity_id, action_id)] = edge_id
                entity_neighbor_count[entity_id] += 1

    # Rule -> KGEntity and IncidentFact -> KGEntity links are bounded by the
    # same entity degree, then composed with existing chunk/action proof edges.
    for entity_id, label in entity_labels.items():
        if entity_generic.get(entity_id):
            continue
        entity_terms = _tokens(label)
        for fact_id, fact in fact_lookup.items():
            if entity_neighbor_count[entity_id] >= MAX_ENTITY_NEIGHBORS:
                break
            if _alignment(_record_terms(fact), entity_terms):
                if fact_id not in graph.nodes:
                    graph.add_node(fact_id, "IncidentFact", field=fact.get("field"), value=fact.get("value"))
                fact_edge = _ensure_edge(graph, fact_id, entity_id, "mentions")
                entity_neighbor_count[entity_id] += 1
                for (candidate_entity, chunk_id), entity_edge in entity_chunk_edges.items():
                    if candidate_entity != entity_id:
                        continue
                    for action_id in action_nodes:
                        direct = direct_edges.get((chunk_id, action_id))
                        if direct and direct[1] == action_nodes[action_id]:
                            paths.append(_path(
                                graph, action_id=action_id,
                                node_ids=[fact_id, entity_id, chunk_id, action_nodes[action_id]],
                                edge_ids=[fact_edge, entity_edge, direct[0]],
                            ))
        for rule_id, rule in rule_lookup.items():
            if entity_neighbor_count[entity_id] >= MAX_ENTITY_NEIGHBORS:
                break
            if _alignment(_record_terms(rule), entity_terms):
                rule_edge = _ensure_edge(graph, rule_id, entity_id, "mentions")
                entity_neighbor_count[entity_id] += 1
                for (candidate_entity, action_id), action_edge in entity_action_edges.items():
                    if candidate_entity == entity_id:
                        paths.append(_path(
                            graph, action_id=action_id,
                            node_ids=[rule_id, entity_id, action_nodes[action_id]],
                            edge_ids=[rule_edge, action_edge],
                        ))

    # Structured constraints and confirmations are governance paths, never
    # positive proof. Pending confirmation keeps the related action unverified.
    constraints = [dict(item) for item in registry.get("constraints", []) if isinstance(item, dict)]
    confirmations = [dict(item) for item in registry.get("confirmations", []) if isinstance(item, dict)]
    for action in action_catalog:
        action_id = str(action.get("action_id") or "")
        if action.get("forbidden") or action.get("blocked"):
            constraints.append({
                "constraint_id": _stable_id("CONSTRAINT", ["action_block", action_id]),
                "constraint_type": "forbidden_action" if action.get("forbidden") else "mandatory_blocked_action",
                "action_id": action_id,
            })
    constraint_nodes: dict[str, dict[str, Any]] = {}
    for item in constraints:
        action_id = str(item.get("action_id") or item.get("target_action_id") or "")
        if action_id not in action_nodes:
            continue
        constraint_id = str(item.get("constraint_id") or _stable_id("CONSTRAINT", item))
        graph.add_node(constraint_id, "Constraint", action_id=action_id, constraint_type=item.get("constraint_type"), resolved=bool(item.get("resolved")))
        constraint_nodes[constraint_id] = item
        edge_id = _ensure_edge(graph, constraint_id, action_nodes[action_id], "blocks", confidence=1.0)
        paths.append(_path(graph, action_id=action_id, node_ids=[constraint_id, action_nodes[action_id]], edge_ids=[edge_id], status="blocked"))
        for rule_id in item.get("rule_ids", []):
            rule_id = str(rule_id)
            if rule_id in rule_lookup:
                rule_edge = _ensure_edge(graph, rule_id, constraint_id, "governed_by")
                paths.append(_path(
                    graph, action_id=action_id,
                    node_ids=[rule_id, constraint_id, action_nodes[action_id]],
                    edge_ids=[rule_edge, edge_id], status="blocked",
                ))

    risk_nodes = []
    for signal in sorted(set(map(str, registry.get("risk_signals", [])))):
        risk_id = _stable_id("RISK", signal)
        graph.add_node(risk_id, "RiskSignal", signal=signal)
        risk_nodes.append(risk_id)

    for item in confirmations:
        confirmation_id = str(item.get("confirmation_id") or _stable_id("CONFIRMATION", item))
        completed = bool(item.get("completed") or str(item.get("status") or "").lower() in {"confirmed", "approved", "completed"})
        graph.add_node(confirmation_id, "Confirmation", completed=completed, status=item.get("status"))
        action_ids = {str(value) for value in item.get("action_ids", [])}
        if item.get("action_id"):
            action_ids.add(str(item["action_id"]))
        if not action_ids:
            action_ids = {
                str(action.get("action_id")) for action in action_catalog
                if action.get("requires_human_confirmation")
            }
        incoming = []
        for constraint_id, constraint in constraint_nodes.items():
            constraint_confirmation = str(constraint.get("confirmation_id") or "")
            if constraint_confirmation == confirmation_id or (
                constraint.get("requires_confirmation") and str(constraint.get("action_id")) in action_ids
            ):
                incoming.append(_ensure_edge(graph, constraint_id, confirmation_id, "requires_confirmation"))
        for risk_id in risk_nodes:
            incoming.append(_ensure_edge(graph, risk_id, confirmation_id, "requires_confirmation"))
        for action_id in sorted(action_ids & set(action_nodes)):
            confirmation_edge = _ensure_edge(graph, confirmation_id, action_nodes[action_id], "confirms", confidence=1.0 if completed else 0.0)
            if incoming:
                for first in incoming:
                    source = graph.edges[first].source_id
                    paths.append(_path(
                        graph, action_id=action_id,
                        node_ids=[source, confirmation_id, action_nodes[action_id]],
                        edge_ids=[first, confirmation_edge],
                        status="confirmation_completed" if completed else "awaiting_confirmation",
                    ))
            else:
                paths.append(_path(
                    graph, action_id=action_id,
                    node_ids=[confirmation_id, action_nodes[action_id]],
                    edge_ids=[confirmation_edge],
                    status="confirmation_completed" if completed else "awaiting_confirmation",
                ))

    # An unsupported action remains represented through an explicit blocking
    # constraint so it cannot become an orphan or an implicit proof.
    connected_actions = {
        edge.target_id for edge in graph.edges.values()
        if edge.target_id in set(action_nodes.values())
    }
    for action_id, action_node in action_nodes.items():
        if action_node in connected_actions:
            continue
        constraint_id = _stable_id("CONSTRAINT", ["unsupported_evidence", action_id])
        graph.add_node(constraint_id, "Constraint", action_id=action_id, constraint_type="unsupported_evidence", resolved=False)
        edge_id = _ensure_edge(graph, constraint_id, action_node, "blocks")
        paths.append(_path(graph, action_id=action_id, node_ids=[constraint_id, action_node], edge_ids=[edge_id], status="blocked"))

    # Remove unused facts/entities/documents before schema validation. Actions,
    # preconditions and governance nodes must remain connected by construction.
    connected = {
        item for edge in graph.edges.values() for item in (edge.source_id, edge.target_id)
    }
    for node_id in list(graph.nodes):
        if node_id not in connected:
            del graph.nodes[node_id]

    nodes = [
        {"node_id": item.node_id, "node_type": item.node_type, **item.attributes}
        for item in sorted(graph.nodes.values(), key=lambda value: value.node_id)
    ]
    edges = [_edge_record(graph, item) for item in sorted(graph.edges)]
    unique_paths = {item["graph_path_id"]: item for item in paths}
    payload = {
        "graph_nodes": nodes,
        "graph_edges": edges,
        "graph_paths": list(unique_paths.values()),
        "graph_node_ids": [item["node_id"] for item in nodes],
        "graph_edge_ids": [item["edge_id"] for item in edges],
        "graph_path_ids": sorted(unique_paths),
        "graph_fingerprint": graph.fingerprint(),
        "graph_schema": {"node_types": sorted(NODE_TYPES), "edge_types": sorted(EDGE_TYPES)},
        "graph_policy": {
            "max_entity_neighbors": MAX_ENTITY_NEIGHBORS,
            "max_path_edges": 4,
            "path_length_decay": 0.9,
            "source_authority_enabled": use_source_authority,
            "authority_weighting_enabled": authority_weighting_enabled,
            "review_status_filter_enabled": use_review_status,
        },
    }
    payload["graph_schema_errors"] = validate_typed_graph_schema(payload)
    return payload


def rebind_action_supports(
    action_catalog: list[dict[str, Any]],
    evidence_registry: dict[str, Any],
    incident: dict[str, Any],
    risk_signals: list[str] | None,
    formal_mode: bool,
    *,
    disabled_components: set[str] | None = None,
) -> dict[str, Any]:
    """Recompute action-specific support IDs from incident, risk and current state."""
    disabled = set(disabled_components or ())
    use_review_status = "no_review_status_filter" not in disabled
    use_source_authority = "no_source_authority" not in disabled
    authority_weighting_enabled = use_source_authority and "no_authority_weighting" not in disabled
    round_number = int(evidence_registry.get("binding_round") or 0) + 1
    incident_tokens = _tokens(incident)
    risk_tokens = _tokens(risk_signals or [])
    collections = (
        ("supporting_rule_ids", "rules", "rule_id", "rule"),
        ("supporting_evidence_chunk_ids", "evidence", "evidence_id", "evidence"),
        ("supporting_state_ids", "states", "state_id", "state"),
        ("supporting_triple_ids", "triples", "triple_id", "triple"),
    )
    rebound: list[dict[str, Any]] = []
    all_bindings: list[dict[str, Any]] = []
    all_conflicts: list[dict[str, Any]] = []
    old_by_action: dict[str, dict[str, list[str]]] = {}
    for source in action_catalog:
        action = deepcopy(source)
        action_id = str(action.get("action_id") or "")
        old_by_action[action_id] = {field: list(map(str, action.get(field, []))) for field in SUPPORT_FIELDS}
        selected_bindings: list[dict[str, Any]] = []
        conflicts: list[dict[str, Any]] = []
        fallback_used = False
        for field, collection, id_key, kind in collections:
            ranked: list[dict[str, Any]] = []
            raw_records = [
                (str(item[id_key]), item) for item in evidence_registry.get(collection, [])
                if isinstance(item, dict) and item.get(id_key)
            ]
            eligible_records = dict(_records(
                evidence_registry, collection, id_key,
                use_review_status=use_review_status,
            ))
            for identifier, record in raw_records:
                binding = _binding_candidate(
                    action, record, kind, identifier=identifier,
                    incident_tokens=incident_tokens, risk_tokens=risk_tokens,
                    use_review_status=use_review_status,
                    use_source_authority=use_source_authority,
                    authority_weighting_enabled=authority_weighting_enabled,
                    binding_round=round_number,
                )
                if binding["entailment_status"] == "contradicts" or binding["stale_penalty"] or binding["conflict_penalty"]:
                    conflicts.append(binding)
                    continue
                if identifier not in eligible_records:
                    continue
                if formal_mode and binding["entailment_status"] != "supports":
                    continue
                if _is_critical(action) and binding["entailment_status"] != "supports":
                    continue
                if binding["eligible"]:
                    fallback_used = fallback_used or binding["entailment_status"] == "mentions"
                    ranked.append(binding)
            ranked.sort(key=lambda item: (-float(item["final_binding_score"]), str(item["support_id"])))
            chosen = ranked[:3]
            action[field] = [str(item["support_id"]) for item in chosen]
            selected_bindings.extend(chosen)
        action["supporting_graph_path_ids"] = []
        action["support_bindings"] = selected_bindings
        action["conflict_supports"] = conflicts
        action["binding_reason"] = sorted({reason for item in selected_bindings for reason in item["binding_reason"]}) or ["no_valid_action_specific_support"]
        action["binding_confidence"] = round(max((float(item["final_binding_score"]) for item in selected_bindings), default=0.0), 6)
        action["fallback_used"] = fallback_used
        action["binding_round"] = round_number
        rebound.append(action)
        all_bindings.extend(selected_bindings)
        all_conflicts.extend(conflicts)

    graph_payload = build_action_centered_graph(
        rebound, evidence_registry,
        use_review_status=use_review_status,
        use_source_authority=use_source_authority,
        authority_weighting_enabled=authority_weighting_enabled,
    )
    evidence_registry.update(graph_payload)
    path_by_action: dict[str, list[str]] = {}
    for path in graph_payload["graph_paths"]:
        if path.get("path_status") in {"verified", "partial"}:
            path_by_action.setdefault(str(path["action_id"]), []).append(str(path["graph_path_id"]))
    for action in rebound:
        action["supporting_graph_path_ids"] = sorted(path_by_action.get(str(action.get("action_id")), []))[:3]

    diffs: list[dict[str, Any]] = []
    for action in rebound:
        action_id = str(action.get("action_id") or "")
        old = old_by_action[action_id]
        diffs.append({
            "action_id": action_id,
            "binding_round": round_number,
            "added": {field: sorted(set(map(str, action.get(field, []))) - set(old[field])) for field in SUPPORT_FIELDS},
            "removed": {field: sorted(set(old[field]) - set(map(str, action.get(field, [])))) for field in SUPPORT_FIELDS},
            "selected_support_ids": [str(item["support_id"]) for item in action["support_bindings"]],
            "conflict_support_ids": [str(item["support_id"]) for item in action["conflict_supports"]],
        })
    evidence_registry["binding_round"] = round_number
    history = {
        "binding_round": round_number,
        "incident_fingerprint": _stable_id("INCIDENT", incident),
        "risk_signal_fingerprint": _stable_id("RISK", sorted(risk_signals or [])),
        "diffs": diffs,
    }
    evidence_registry.setdefault("support_binding_history", []).append(history)
    evidence_registry["support_bindings"] = all_bindings
    evidence_registry["support_conflicts"] = all_conflicts
    evidence_registry["support_binding_policy"] = {
        "incident_aware": True,
        "risk_aware": True,
        "critical_mentions_fallback_allowed": False,
        "review_status_filter_enabled": use_review_status,
        "source_authority_enabled": use_source_authority,
        "authority_weighting_enabled": authority_weighting_enabled,
        "real_world_execution_allowed": False,
    }
    return {
        "action_catalog": rebound,
        "binding_diffs": diffs,
        "binding_records": all_bindings,
        "conflict_records": all_conflicts,
        "binding_round": round_number,
        "evidence_registry": evidence_registry,
    }


__all__ = [
    "SUPPORT_FIELDS", "build_action_centered_graph", "rebind_action_supports",
]
