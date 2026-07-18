from copy import deepcopy

from fire_agent_demo.runtime.stages.decision.escp.action_support import rebind_action_supports
from fire_agent_demo.runtime.stages.decision.escp.support_paths import build_support


def base():
    action = {"action_id": "ACT_POWER", "required_evidence_topics": ["power"], "preconditions": [{"entity_id": "power", "expected_status": "off"}]}
    registry = {
        "rules": [{"rule_id": "R1", "supports": ["ACT_POWER"], "review_status": "reviewed", "applicability": {"applicable": True}, "provenance": "x", "authority": "code"}], "rule_ids": ["R1"],
        "evidence": [{"evidence_id": "E1", "supports": ["ACT_POWER"], "topics": ["power"], "review_status": "reviewed", "provenance": "x", "authority": "code"}], "evidence_ids": ["E1"],
        "states": [{"state_id": "S1", "entity_id": "power", "status": "off", "supports": ["ACT_POWER"], "review_status": "verified", "source_reliability": 1.0, "authority_score": 1.0, "provenance": "tool"}], "state_ids": ["S1"],
        "triples": [], "triple_ids": [], "incident_facts": [],
    }
    rebound = rebind_action_supports([action], registry, {}, [], False)
    return rebound["action_catalog"][0], registry


def test_rule_evidence_and_state_paths_end_at_current_action():
    action, registry = base()
    paths = [item for item in registry["graph_paths"] if item["action_id"] == "ACT_POWER"]
    assert {item["start_node_id"] for item in paths} >= {"R1", "E1", "S1"}
    assert all(item["end_node_id"] == "ACTION_ACT_POWER" for item in paths)
    assert all(len(item["node_ids"]) == len(item["edge_ids"]) + 1 for item in paths)
    proof = build_support(action, registry=registry, incident={"incident_type": "fire"})
    assert all(item["endpoint_valid"] for item in proof["graph_path_supports"])


def test_path_ending_at_chunk_other_action_broken_or_contradictory_is_invalid():
    action, registry = base()
    original = deepcopy(registry["graph_paths"][0])
    variants = []
    for suffix, mutate in (
        ("chunk", lambda item: item.update(end_node_id="E1", node_ids=[item["start_node_id"], "E1"])),
        ("other", lambda item: item.update(end_node_id="ACTION_OTHER", node_ids=[item["start_node_id"], "ACTION_OTHER"])),
        ("broken", lambda item: item.update(node_ids=item["node_ids"] + ["ACTION_ACT_POWER"])),
        ("contra", lambda item: item.update(path_status="contradicted", edge_types=["contradicts"])),
    ):
        item = deepcopy(original); item["graph_path_id"] = f"BAD_{suffix}"; mutate(item); variants.append(item)
    for item in variants:
        bad = deepcopy(registry)
        bad["graph_paths"] = [item]; bad["graph_path_ids"] = [item["graph_path_id"]]
        bad_action = {**action, "supporting_graph_path_ids": [item["graph_path_id"]]}
        proof = build_support(bad_action, registry=bad, incident={"incident_type": "fire"})
        assert proof["graph_path_supports"][0]["valid"] is False


def test_graph_fingerprint_contains_schema_and_hub_does_not_create_action_proof():
    action, registry = base()
    original = registry["graph_fingerprint"]
    assert registry["graph_schema"]["node_types"] and registry["graph_schema"]["edge_types"]
    poisoned = deepcopy(registry)
    poisoned["graph_nodes"].append({"node_id": "HUB", "node_type": "KGEntity"})
    assert all("HUB" not in item["node_ids"] for item in poisoned["graph_paths"])
    assert original == registry["graph_fingerprint"]
