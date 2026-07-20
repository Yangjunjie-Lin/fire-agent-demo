from fire_agent_demo.runtime.stages.decision.escp.action_support import rebind_action_supports


def registry(evidence):
    return {"evidence": evidence, "evidence_ids": [item["evidence_id"] for item in evidence], "rules": [], "rule_ids": [], "states": [], "state_ids": [], "triples": [], "triple_ids": [], "incident_facts": []}


def test_new_relevant_evidence_binds_and_unrelated_does_not():
    action = {"action_id": "ACT_POWER", "required_evidence_topics": ["power_isolation"], "supporting_evidence_chunk_ids": ["OLD"]}
    result = rebind_action_supports([action], registry([
        {"evidence_id": "NEW", "topics": ["power_isolation"], "claim": "power isolation", "supports": ["ACT_POWER"], "review_status": "reviewed", "provenance": "test", "authority": "fire_code"},
        {"evidence_id": "NOISE", "text": "cafeteria schedule", "review_status": "reviewed", "provenance": "test"},
    ]), {}, [], False)
    rebound = result["action_catalog"][0]
    assert rebound["supporting_evidence_chunk_ids"] == ["NEW"]
    assert "OLD" in result["binding_diffs"][0]["removed"]["supporting_evidence_chunk_ids"]
    assert "NOISE" not in rebound["supporting_evidence_chunk_ids"]


def test_rejected_and_stale_supports_are_removed_and_formal_has_no_fallback():
    action = {"action_id": "ACT_OPTIONAL", "supporting_evidence_chunk_ids": ["REJECTED"], "supporting_state_ids": ["STALE"]}
    reg = registry([{"evidence_id": "REJECTED", "supports": ["ACT_OPTIONAL"], "review_status": "rejected"}, {"evidence_id": "MENTION", "text": "ACT_OPTIONAL mentioned", "review_status": "reviewed"}])
    reg.update({"states": [{"state_id": "STALE", "entity_id": "x", "is_stale": True, "supports": ["ACT_OPTIONAL"]}], "state_ids": ["STALE"]})
    result = rebind_action_supports([action], reg, {}, [], True)["action_catalog"][0]
    assert result["supporting_evidence_chunk_ids"] == []
    assert result["supporting_state_ids"] == []
    assert result["fallback_used"] is False


def test_binding_round_and_diff_are_stable_not_global_top_k():
    actions = [{"action_id": "A"}, {"action_id": "B"}]
    reg = registry([{"evidence_id": "EA", "supports": ["A"], "review_status": "reviewed", "provenance": "x"}, {"evidence_id": "EB", "supports": ["B"], "review_status": "reviewed", "provenance": "x"}])
    result = rebind_action_supports(actions, reg, {}, [], False)
    assert result["binding_round"] == 1
    assert result["action_catalog"][0]["supporting_evidence_chunk_ids"] == ["EA"]
    assert result["action_catalog"][1]["supporting_evidence_chunk_ids"] == ["EB"]
