from fire_agent_demo.runtime.stages.decision.escp.support_paths import build_support


def proof(action, evidence, formal=False):
    registry = {"evidence_ids": [evidence["evidence_id"]], "evidence": [evidence]}
    if formal:
        registry["resource_mode"] = "formal"
    action = {**action, "supporting_evidence_chunk_ids": [evidence["evidence_id"]]}
    return build_support(action, registry=registry, incident={"incident_type": "fire"})


def test_empty_metadata_is_zero_unknown_and_formal_rejects():
    result = proof({"action_id": "ACT_X"}, {"evidence_id": "E", "review_status": "reviewed"}, formal=True)
    support = result["evidence_supports"][0]
    assert support["lexical_relevance"] == 0
    assert support["entailment_status"] == "unknown"
    assert result["support_status"] != "verified"


def test_generic_fire_words_only_mention_not_power_support():
    result = proof({"action_id": "ACT_POWER", "description": "verify electrical power isolation", "critical": True}, {"evidence_id": "E", "text": "fire smoke safety incident", "review_status": "reviewed", "provenance": "x"})
    assert result["evidence_supports"][0]["entailment_status"] in {"mentions", "unknown"}
    assert result["support_status"] != "verified"


def test_explicit_support_can_verify_and_mentions_cannot():
    supported = proof({"action_id": "ACT_POWER"}, {"evidence_id": "E", "supports": ["ACT_POWER"], "review_status": "reviewed", "provenance": "x", "authority": "code"})
    mentioned = proof({"action_id": "ACT_POWER", "description": "power isolation"}, {"evidence_id": "M", "text": "power isolation is mentioned", "review_status": "reviewed", "provenance": "x"})
    assert supported["evidence_supports"][0]["entailment_status"] == "supports"
    assert supported["support_status"] == "verified"
    assert mentioned["evidence_supports"][0]["entailment_status"] == "mentions"
    assert mentioned["support_status"] != "verified"


def test_contradiction_wins_over_lexical_overlap():
    result = proof({"action_id": "ACT_POWER", "description": "power isolation"}, {"evidence_id": "E", "text": "power isolation", "stance": "contradicts", "review_status": "reviewed", "provenance": "x"})
    assert result["support_status"] == "contradicted"
