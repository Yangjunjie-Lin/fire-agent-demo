"""Semantic, action-specific proof-carrying support verification."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from fire_agent_demo.runtime.stages.decision.escp.entailment import DeterministicEntailmentProvider
from fire_agent_demo.runtime.stages.context.evidence.retrieval.typed_graph import NEGATIVE_PROOF_EDGES, validate_typed_graph_schema


DIMENSIONS = (
    "existence", "relevance", "entailment", "applicability", "freshness",
    "provenance", "path_validity", "state_consistency",
)


def _support_id(action_id: str, payload: dict[str, Any]) -> str:
    digest = hashlib.sha256(json.dumps([action_id, payload], sort_keys=True, default=str).encode()).hexdigest()[:16].upper()
    return f"SUPPORT_{digest}"


def _records(registry: dict[str, Any], key: str, id_key: str) -> dict[str, dict[str, Any]]:
    return {
        str(item.get(id_key)): item
        for item in registry.get(key, [])
        if isinstance(item, dict) and item.get(id_key)
    }


def _tokens(value: Any) -> set[str]:
    if isinstance(value, dict):
        text = " ".join(str(item) for item in value.values() if item not in (None, "", [], {})).lower()
    elif isinstance(value, (list, tuple, set)):
        text = " ".join(str(item) for item in value).lower()
    else:
        text = str(value).lower()
    return {item for item in re.findall(r"[\w\u4e00-\u9fff]+", text) if len(item) > 1}


def _semantic_relevance(action: dict[str, Any], record: dict[str, Any]) -> float:
    action_terms = _tokens({
        "action_id": action.get("action_id"), "title": action.get("title"),
        "description": action.get("description"), "topics": action.get("evidence_topics") or action.get("required_evidence_topics"),
        "targets": action.get("targets"), "preconditions": action.get("preconditions"),
    })
    record_terms = _tokens({
        "title": record.get("title"), "text": record.get("text"), "topics": record.get("topics"),
        "risk_signals": record.get("risk_signals"), "subject": record.get("subject"),
        "relation": record.get("relation"), "object": record.get("object"), "entity_id": record.get("entity_id"),
    })
    if not record_terms:
        return 0.0
    overlap = action_terms & record_terms
    return min(1.0, len(overlap) / max(1, min(4, len(action_terms))))


def _incident_facts(incident: dict[str, Any]) -> list[dict[str, Any]]:
    facts = []
    for field, value in sorted(incident.items()):
        if value in (None, "", [], {}):
            continue
        digest = hashlib.sha256(json.dumps([field, value], ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:16].upper()
        facts.append({
            "fact_id": f"FACT_{digest}", "field": field, "value": value,
            "source": "deterministic_incident_parser", "confidence": 1.0,
            "authoritative": True,
        })
    return facts


def build_support(
    action: dict[str, Any],
    *,
    registry: dict[str, Any],
    incident: dict[str, Any],
    mandatory_confirmation_ids: list[str] | None = None,
) -> dict[str, Any]:
    action_id = str(action.get("action_id") or "")
    formal = str(registry.get("resource_mode") or "development") == "formal"
    critical = bool(action.get("critical") or action.get("safety_critical") or action.get("high_risk"))
    entailment_provider = DeterministicEntailmentProvider()
    errors: list[str] = []
    contradictions: list[dict[str, Any]] = []
    facts = _incident_facts(incident)

    rules = _records(registry, "rules", "rule_id")
    evidence = _records(registry, "evidence", "evidence_id")
    states = _records(registry, "states", "state_id")
    triples = _records(registry, "triples", "triple_id")
    paths = _records(registry, "graph_paths", "graph_path_id")
    declared_ids = {
        "rule": set(map(str, registry.get("rule_ids", []))),
        "evidence": set(map(str, registry.get("evidence_ids", []))),
        "state": set(map(str, registry.get("state_ids", []))),
        "triple": set(map(str, registry.get("triple_ids", []))),
        "path": set(map(str, registry.get("graph_path_ids", []))),
    }

    def resolve(kind: str, ids: list[Any], lookup: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        resolved = []
        for raw in ids:
            identifier = str(raw)
            if identifier not in declared_ids[kind] and identifier not in lookup:
                errors.append(f"unknown_{kind}_id:{identifier}")
                continue
            resolved.append({"id": identifier, "record": lookup.get(identifier, {}), "exists": True})
        return resolved

    rule_supports = resolve("rule", action.get("supporting_rule_ids", []), rules)
    evidence_supports = resolve("evidence", action.get("supporting_evidence_chunk_ids", []), evidence)
    state_supports = resolve("state", action.get("supporting_state_ids", []), states)
    triple_supports = resolve("triple", action.get("supporting_triple_ids", []), triples)
    graph_supports = resolve("path", action.get("supporting_graph_path_ids", []), paths)

    relevance_values: list[float] = []
    applicability_values: list[float] = []
    entailment_values: list[float] = []
    provenance_values: list[float] = []
    stale_state_ids: list[str] = []
    conflicting_state_ids: list[str] = []

    for support in rule_supports:
        record = support["record"]
        relevance = _semantic_relevance(action, record)
        entailment = entailment_provider.evaluate(action, record, support_kind="rule")
        applicability = record.get("applicability") or {}
        applicable = applicability.get("applicable", True)
        review_ok = record.get("review_status") not in {"rejected", "invalid"}
        effective_ok = not record.get("expired") and record.get("conflict_status") not in {"unresolved", "contradicted"}
        valid = bool(applicable and review_ok and effective_ok)
        if formal and record.get("review_status") not in {"reviewed", "verified", "approved"}:
            valid = False
            errors.append(f"unreviewed_rule_formal:{support['id']}")
        if formal and relevance == 0:
            valid = False
            errors.append(f"metadata_sparse_rule_formal:{support['id']}")
        if entailment["entailment_status"] == "contradicts":
            valid = False
            contradictions.append({"type": "rule_contradiction", "rule_id": support["id"]})
        if critical and entailment["entailment_status"] != "supports":
            valid = False
            errors.append(f"critical_rule_not_entailing:{support['id']}")
        if not valid:
            errors.append(f"invalid_or_inapplicable_rule:{support['id']}")
        support.update({
            "existence_valid": bool(record), "lexical_relevance": relevance,
            "topic_alignment": float(bool(set(map(str, action.get("required_evidence_topics", action.get("evidence_topics", [])))) & set(map(str, record.get("topics", []))))),
            "claim_alignment": entailment["entailment_confidence"] if entailment["reason"] in {"topic_and_claim_alignment", "rule_obligation"} else 0.0,
            "action_alignment": entailment["entailment_confidence"] if entailment["entailment_status"] == "supports" else 0.0,
            **entailment, "relevance": relevance, "applicable": valid,
            "review_valid": review_ok, "authority_valid": bool(record.get("authority") or record.get("authority_score") is not None),
            "review_status": record.get("review_status"), "provenance_valid": bool(record.get("provenance")),
        })
        relevance_values.append(relevance)
        applicability_values.append(float(valid))
        entailment_values.append(float(valid and entailment["entailment_status"] == "supports"))
        provenance_values.append(float(bool(record.get("provenance"))))

    for support in evidence_supports:
        record = support["record"]
        relevance = _semantic_relevance(action, record)
        entailment = entailment_provider.evaluate(action, record, support_kind="evidence")
        contradicted = bool(record.get("contradiction_group") or entailment["entailment_status"] == "contradicts")
        review_ok = record.get("review_status") not in {"rejected", "invalid"}
        if formal and record.get("review_status") not in {"reviewed", "verified", "approved"}:
            review_ok = False
            errors.append(f"unreviewed_evidence_formal:{support['id']}")
        if formal and relevance == 0:
            review_ok = False
            errors.append(f"metadata_sparse_evidence_formal:{support['id']}")
        if relevance < 0.25 and entailment["entailment_status"] != "supports":
            errors.append(f"irrelevant_evidence:{support['id']}")
        if critical and entailment["entailment_status"] != "supports":
            errors.append(f"critical_evidence_not_entailing:{support['id']}")
        if contradicted:
            contradictions.append({"type": "evidence_contradiction", "evidence_id": support["id"]})
        support.update({
            "existence_valid": bool(record), "lexical_relevance": relevance,
            "topic_alignment": float(bool(set(map(str, action.get("required_evidence_topics", action.get("evidence_topics", [])))) & set(map(str, record.get("topics", []))))),
            "claim_alignment": entailment["entailment_confidence"] if entailment["reason"] == "topic_and_claim_alignment" else 0.0,
            "action_alignment": entailment["entailment_confidence"] if entailment["entailment_status"] == "supports" else 0.0,
            **entailment, "relevance": relevance, "entails": entailment["entailment_status"] == "supports" and not contradicted,
            "contradicted": contradicted, "review_valid": review_ok,
            "authority_valid": bool(record.get("authority") or record.get("authority_score") is not None),
            "review_status": record.get("review_status"), "provenance_valid": bool(record.get("provenance")),
        })
        relevance_values.append(relevance)
        entailment_values.append(float(entailment["entailment_status"] == "supports" and not contradicted and review_ok))
        provenance_values.append(float(bool(record.get("provenance"))))

    linked_evidence_ids = {item["id"] for item in evidence_supports}
    path_validity_values: list[float] = []
    for support in triple_supports:
        record = support["record"]
        linked = {str(record.get("source_chunk_id") or "")} | set(map(str, record.get("linked_chunk_ids", [])))
        relevant = _semantic_relevance(action, record) >= 0.25 or bool(linked & linked_evidence_ids)
        valid = bool(record) and bool(linked & linked_evidence_ids) and relevant and record.get("review_status") not in {"rejected", "poisoned"}
        if not valid:
            errors.append(f"orphan_or_irrelevant_triple:{support['id']}")
        support.update({"linked_chunk_ids": sorted(linked - {""}), "action_relevant": relevant, "valid": valid})
        path_validity_values.append(float(valid))

    graph_nodes = set(map(str, registry.get("graph_node_ids", [])))
    graph_edges = set(map(str, registry.get("graph_edge_ids", [])))
    graph_node_lookup = {str(item.get("node_id")): item for item in registry.get("graph_nodes", []) if isinstance(item, dict) and item.get("node_id")}
    graph_edge_lookup = {str(item.get("edge_id")): item for item in registry.get("graph_edges", []) if isinstance(item, dict) and item.get("edge_id")}
    graph_schema_errors = validate_typed_graph_schema(registry)
    action_node = action_id if action_id.startswith("ACTION_") else f"ACTION_{action_id}"
    for support in graph_supports:
        record = support["record"]
        nodes = list(map(str, record.get("node_ids", [])))
        edges = list(map(str, record.get("edge_ids", [])))
        chunks = set(map(str, record.get("supporting_chunk_ids", [])))
        endpoints_registered = bool(graph_nodes) and all(item in graph_nodes for item in nodes)
        edges_registered = bool(graph_edges) and all(item in graph_edges for item in edges)
        endpoint = nodes[-1] if nodes else ""
        endpoint_record = graph_node_lookup.get(endpoint, {})
        endpoints_ok = endpoints_registered and (
            endpoint == action_node
            or (endpoint_record.get("node_type") == "Precondition" and str(endpoint_record.get("action_id")) == action_id)
        )
        continuous = bool(nodes and len(nodes) == len(edges) + 1)
        if continuous and edges_registered:
            continuous = all(
                graph_edge_lookup.get(edge_id, {}).get("source_id") == nodes[index]
                and graph_edge_lookup.get(edge_id, {}).get("target_id") == nodes[index + 1]
                for index, edge_id in enumerate(edges)
            )
        chunk_registry = set(map(str, registry.get("evidence_ids", [])))
        linked_ok = all(item in chunk_registry for item in chunks) and (bool(chunks & linked_evidence_ids) or not chunks)
        confidence_ok = float(record.get("path_confidence") or 0.0) >= 0.5
        edge_types = list(map(str, record.get("edge_types", []))) or [str(graph_edge_lookup.get(item, {}).get("edge_type") or "") for item in edges]
        node_records = [graph_node_lookup.get(item, {}) for item in nodes]
        has_constraint = any(item.get("node_type") == "Constraint" for item in node_records)
        has_unconfirmed = any(item.get("node_type") == "Confirmation" and item.get("completed") is not True for item in node_records)
        has_generic_hub = any(item.get("node_type") == "KGEntity" and item.get("generic_hub") is True for item in node_records)
        path_schema_errors = [item for item in graph_schema_errors if support["id"] in item]
        prohibited = bool(
            record.get("prohibited") or record.get("contradictory")
            or record.get("path_status") not in {"verified", "partial"}
            or any(item in NEGATIVE_PROOF_EDGES for item in edge_types)
            or has_constraint or has_unconfirmed or has_generic_hub
        )
        valid = bool(
            record and nodes and edges and endpoints_ok and edges_registered
            and continuous and linked_ok and confidence_ok and not prohibited
            and not path_schema_errors
        )
        if not valid:
            errors.append(f"broken_or_irrelevant_graph_path:{support['id']}")
        support.update({
            "valid": valid, "continuous": continuous, "endpoint_valid": endpoints_ok,
            "edges_registered": edges_registered, "linked_chunk_ids": sorted(chunks),
            "edge_types": edge_types, "constraint_free": not has_constraint,
            "confirmation_complete": not has_unconfirmed,
            "generic_hub_free": not has_generic_hub,
            "graph_schema_errors": path_schema_errors,
        })
        path_validity_values.append(float(valid))

    freshness_values: list[float] = []
    state_consistency_values: list[float] = []
    for support in state_supports:
        record = support["record"]
        relevance = _semantic_relevance(action, record)
        entailment = entailment_provider.evaluate(action, record, support_kind="state")
        stale = bool(record.get("is_stale"))
        conflicted = bool(record.get("conflicts_with") or record.get("unresolved_conflict"))
        superseded = bool(record.get("superseded_by"))
        rejected = record.get("review_status") == "rejected"
        reliable = float(record.get("source_reliability") if record.get("source_reliability") is not None else 0.5) >= 0.5
        if stale:
            stale_state_ids.append(support["id"])
        if conflicted:
            conflicting_state_ids.append(support["id"])
        valid = bool(not stale and not conflicted and not superseded and not rejected and reliable and entailment["entailment_status"] == "supports")
        if formal and relevance == 0:
            valid = False
            errors.append(f"metadata_sparse_state_formal:{support['id']}")
        if critical and entailment["entailment_status"] != "supports":
            errors.append(f"critical_state_not_entailing:{support['id']}")
        if not valid:
            errors.append(f"invalid_state_support:{support['id']}")
        support.update({
            "existence_valid": bool(record), "lexical_relevance": relevance,
            "topic_alignment": 0.0, "claim_alignment": 0.0,
            "action_alignment": entailment["entailment_confidence"] if entailment["entailment_status"] == "supports" else 0.0,
            **entailment, "relevance": relevance, "fresh": not stale, "consistent": not conflicted,
            "source_reliable": reliable, "review_valid": not rejected,
            "authority_valid": reliable, "provenance_valid": bool(record.get("provenance")), "valid": valid,
        })
        relevance_values.append(relevance)
        freshness_values.append(float(not stale and not superseded))
        state_consistency_values.append(float(not conflicted and not rejected))
        entailment_values.append(float(entailment["entailment_status"] == "supports" and valid))
        provenance_values.append(float(bool(record.get("provenance"))))

    precondition_checks = []
    available_state_entities = {str(item["record"].get("entity_id") or "") for item in state_supports}
    for value in action.get("preconditions", []):
        if isinstance(value, dict):
            target = str(value.get("entity_id") or value.get("state_id") or value.get("id") or "")
            satisfied = bool(value.get("satisfied", target in available_state_entities))
            hard = bool(value.get("hard", True))
        else:
            target, satisfied, hard = str(value), str(value) in available_state_entities, True
        precondition_checks.append({"precondition": target, "satisfied": satisfied, "hard": hard})

    confirmation_support = list(mandatory_confirmation_ids or []) if action_id == "ACT_REQUEST_HUMAN_CONFIRMATION" else []
    if action_id == "ACT_REQUEST_HUMAN_CONFIRMATION" and action.get("deterministic_confirmation_control") and not confirmation_support:
        confirmation_support = ["DETERMINISTIC_ENVELOPE_HITL_REQUIREMENT"]
    if confirmation_support:
        # A deterministic mandatory-confirmation constraint directly entails
        # the control action that requests that confirmation. It does not
        # entail any operational/field action.
        relevance_values.append(1.0)
        entailment_values.append(1.0)
        applicability_values.append(1.0)
        provenance_values.append(1.0)
    referenced_count = sum(map(len, (rule_supports, evidence_supports, state_supports, triple_supports, graph_supports))) + len(confirmation_support)
    semantic_supports = rule_supports + evidence_supports + state_supports
    if (
        referenced_count
        and not any(item.get("entailment_status") == "supports" for item in semantic_supports)
        and not confirmation_support
        and not any(item.startswith("irrelevant_") for item in errors)
    ):
        errors.append("no_entailing_support")
    existence = 1.0 if referenced_count and not any(item.startswith("unknown_") for item in errors) else (0.5 if facts else 0.0)
    dimensions = {
        "existence": existence,
        "relevance": sum(relevance_values) / len(relevance_values) if relevance_values else (0.5 if facts else 0.0),
        "entailment": sum(entailment_values) / len(entailment_values) if entailment_values else 0.0,
        "applicability": sum(applicability_values) / len(applicability_values) if applicability_values else 1.0,
        "freshness": sum(freshness_values) / len(freshness_values) if freshness_values else 1.0,
        "provenance": sum(provenance_values) / len(provenance_values) if provenance_values else (0.5 if facts else 0.0),
        "path_validity": sum(path_validity_values) / len(path_validity_values) if path_validity_values else 1.0,
        "state_consistency": sum(state_consistency_values) / len(state_consistency_values) if state_consistency_values else 1.0,
    }
    dimensions = {key: round(max(0.0, min(1.0, float(value))), 6) for key, value in dimensions.items()}
    score = round(sum(dimensions.values()) / len(DIMENSIONS), 6)
    contradicted = bool(contradictions)
    fatal = any(item.startswith(("unknown_", "invalid_or_", "irrelevant_", "orphan_", "broken_", "invalid_graph_", "invalid_state_", "no_entailing_", "critical_", "metadata_sparse_")) for item in errors)
    status = "contradicted" if contradicted else ("verified" if score >= 0.7 and not fatal else ("partial" if score >= 0.35 else "unsupported"))
    body = {
        "incident_fact_supports": facts,
        "rule_supports": rule_supports,
        "evidence_supports": evidence_supports,
        "triple_supports": triple_supports,
        "graph_path_supports": graph_supports,
        "state_supports": state_supports,
        "precondition_checks": precondition_checks,
        "contradiction_checks": contradictions,
    }
    return {
        "support_path_id": _support_id(action_id, body), "action_id": action_id, **body,
        "support_dimensions": dimensions, "support_score": score, "support_status": status,
        "verification_errors": sorted(set(errors)),
        "incident_fact_ids": [item["fact_id"] for item in facts],
        "rule_ids": [item["id"] for item in rule_supports],
        "evidence_chunk_ids": [item["id"] for item in evidence_supports],
        "triple_ids": [item["id"] for item in triple_supports],
        "graph_path_ids": [item["id"] for item in graph_supports],
        "state_ids": [item["id"] for item in state_supports],
        "confirmation_ids": confirmation_support,
        "stale_state_ids": sorted(set(stale_state_ids)),
        "conflicting_state_ids": sorted(set(conflicting_state_ids)),
        "preconditions": list(action.get("preconditions") or []),
        "unresolved_constraints": sorted(set(errors)),
    }


__all__ = ["DIMENSIONS", "build_support"]
