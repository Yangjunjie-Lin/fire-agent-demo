from copy import deepcopy

from fire_agent_demo.runtime.stages.decision.escp.action_support import rebind_action_supports
from fire_agent_demo.runtime.stages.context.evidence.retrieval.typed_graph import validate_typed_graph_schema


def graph_fixture(confirmation_status="confirmed"):
    action = {"action_id": "ACT_POWER", "required_evidence_topics": ["power_isolation"], "preconditions": [{"entity_id": "power", "expected_status": "off"}], "requires_human_confirmation": True}
    registry = {
        "incident_facts": [{"fact_id": "FACT_POWER", "field": "hazard", "value": "electrical power isolation", "confidence": 1.0}],
        "rules": [{"rule_id": "RULE_POWER", "text": "power isolation constraint", "supports": ["ACT_POWER"], "review_status": "reviewed", "provenance": "official", "authority_score": 0.9}],
        "rule_ids": ["RULE_POWER"],
        "evidence": [{"evidence_id": "E_POWER", "text": "electrical power isolation before suppression", "topics": ["power_isolation"], "supports": ["ACT_POWER"], "review_status": "reviewed", "provenance": "official", "authority_score": 0.9}],
        "evidence_ids": ["E_POWER"],
        "states": [{"state_id": "STATE_POWER", "entity_id": "power", "status": "off", "supports": ["ACT_POWER"], "review_status": "verified", "provenance": "tool", "authority_score": 1.0}],
        "state_ids": ["STATE_POWER"],
        "triples": [{"triple_id": "T_POWER", "subject": "power isolation", "relation": "supports", "object": "electrical suppression", "source_chunk_id": "E_POWER", "supports": ["ACT_POWER"], "review_status": "reviewed"}],
        "triple_ids": ["T_POWER"],
        "constraints": [{"constraint_id": "C_POWER", "constraint_type": "safety_precondition", "action_id": "ACT_POWER", "rule_ids": ["RULE_POWER"], "requires_confirmation": True, "confirmation_id": "CONF_POWER"}],
        "confirmations": [{"confirmation_id": "CONF_POWER", "status": confirmation_status, "action_ids": ["ACT_POWER"]}],
        "risk_signals": ["electrical_risk"],
    }
    result = rebind_action_supports([action], registry, {"hazard": "electrical power isolation"}, ["electrical_risk"], False)
    return result["evidence_registry"]


def test_incident_evidence_action_and_incident_entity_evidence_action_paths_exist():
    graph = graph_fixture()
    paths = graph["graph_paths"]
    types = {item["node_id"]: item["node_type"] for item in graph["graph_nodes"]}
    assert any([types[node] for node in path["node_ids"]] == ["IncidentFact", "EvidenceChunk", "Action"] for path in paths)
    assert any([types[node] for node in path["node_ids"]] == ["IncidentFact", "KGEntity", "EvidenceChunk", "Action"] for path in paths)
    assert validate_typed_graph_schema(graph) == []


def test_rule_constraint_action_state_precondition_action_and_rule_entity_action_exist():
    graph = graph_fixture()
    types = {item["node_id"]: item["node_type"] for item in graph["graph_nodes"]}
    typed_paths = [[types[node] for node in path["node_ids"]] for path in graph["graph_paths"]]
    assert ["Rule", "Constraint", "Action"] in typed_paths
    assert ["DynamicState", "Precondition", "Action"] in typed_paths
    assert ["Rule", "KGEntity", "Action"] in typed_paths


def test_validator_rejects_other_action_contradiction_orphan_invalid_edge_and_generic_hub():
    graph = graph_fixture()
    path = next(item for item in graph["graph_paths"] if item["path_status"] == "verified")
    bad = deepcopy(graph)
    other = {"node_id": "ACTION_OTHER", "node_type": "Action", "action_id": "OTHER"}
    bad["graph_nodes"].append(other); bad["graph_node_ids"].append("ACTION_OTHER")
    bad_path = deepcopy(path); bad_path["graph_path_id"] = "BAD_OTHER"; bad_path["end_node_id"] = "ACTION_OTHER"; bad_path["node_ids"][-1] = "ACTION_OTHER"
    bad["graph_paths"] = [bad_path]
    errors = validate_typed_graph_schema(bad)
    assert any("path_not_continuous:BAD_OTHER" in item or "proof_targets_other_action:BAD_OTHER" in item for item in errors)

    orphan = {"graph_nodes": [{"node_id": "ORPHAN", "node_type": "KGEntity"}], "graph_edges": [], "graph_paths": []}
    assert "orphan_node:ORPHAN" in validate_typed_graph_schema(orphan)

    invalid = {"graph_nodes": [{"node_id": "R", "node_type": "Rule"}, {"node_id": "S", "node_type": "DynamicState"}], "graph_edges": [{"edge_id": "E", "source_id": "R", "target_id": "S", "edge_type": "blocks", "supporting_chunk_ids": []}], "graph_paths": []}
    assert any(item.startswith("invalid_edge_endpoints:E") for item in validate_typed_graph_schema(invalid))

    poisoned = deepcopy(graph)
    entity = next(item for item in poisoned["graph_nodes"] if item["node_type"] == "KGEntity")
    entity["generic_hub"] = True
    poisoned_path = next(item for item in poisoned["graph_paths"] if entity["node_id"] in item["node_ids"])
    poisoned_path["path_status"] = "verified"
    assert any("generic_hub_in_positive_proof" in item for item in validate_typed_graph_schema(poisoned))
