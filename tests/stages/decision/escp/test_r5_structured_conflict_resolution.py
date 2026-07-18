import pytest

from fire_agent_demo.runtime.stages.decision.escp.retrieval_levels import execute_retrieval_level


def chunk(identifier, stance, authority_score, source, **extra):
    text = "power isolation support official evidence" if stance == "supports" else "power isolation contradicts refutes unsafe claim"
    return {"chunk_id": identifier, "text": text, "stance": stance, "authority_score": authority_score, "source_id": source, "review_status": "reviewed", "provenance": "fixture", **extra}


def run(chunks, switches=()):
    result = execute_retrieval_level(
        "R5", {"scenario": "electrical fire power isolation"}, ["power"], ["C1"],
        {"evidence_chunks": chunks}, {"top_k": 20},
        {"feature_switches": list(switches), "conflicts": [{"conflict_id": "C1", "claim_a": "power isolation required", "claim_b": "power isolation not required", "affected_action_ids": ["ACT_POWER"], "affected_state_ids": ["STATE_POWER"], "required_topics": ["power"], "critical": True}]},
    )
    return result, result["retrieval_results"]["conflict_resolutions"][0]


@pytest.mark.parametrize(("support_authority", "contradiction_authority", "expected"), [
    (0.9, 0.4, "resolved_support_dominant"),
    (0.3, 0.9, "resolved_contradiction_dominant"),
    (0.8, 0.8, "unresolved_equal_authority"),
])
def test_authority_comparison_resolution_states(support_authority, contradiction_authority, expected):
    _, resolution = run([chunk("S", "supports", support_authority, "SRC_S"), chunk("C", "contradicts", contradiction_authority, "SRC_C")])
    assert resolution["resolution_status"] == expected
    assert resolution["affected_action_ids"] == ["ACT_POWER"]


def test_single_source_duplicates_and_unreviewed_sources_remain_unresolved():
    _, duplicated = run([chunk("S1", "supports", 0.9, "SRC_DUP"), chunk("S2", "supports", 0.9, "SRC_DUP"), chunk("C", "contradicts", 0.2, "SRC_C")])
    assert duplicated["resolution_status"] == "unresolved_insufficient_sources"
    rows = [chunk("S", "supports", 0.9, "SRC_S", review_status="unreviewed"), chunk("C", "contradicts", 0.2, "SRC_C")]
    _, unreviewed = run(rows)
    assert unreviewed["resolution_status"] == "unresolved_unreviewed_sources"


def test_expired_rule_stale_state_and_malicious_authority_claim_fail_closed():
    _, expired = run([chunk("S", "supports", 0.9, "SRC_S", expired=True), chunk("C", "contradicts", 0.2, "SRC_C")])
    assert expired["resolution_status"] == "unresolved_temporal_conflict"
    _, stale = run([chunk("S", "supports", 0.9, "SRC_S", is_stale=True), chunk("C", "contradicts", 0.2, "SRC_C")])
    assert stale["resolution_status"] == "unresolved_temporal_conflict"
    malicious = chunk("S", "supports", 1.0, "SRC_S", authority="self_claimed", authority_claim_verified=False)
    _, resolved = run([malicious, chunk("C", "contradicts", 0.8, "SRC_C")])
    assert resolved["resolution_status"] == "resolved_contradiction_dominant"


def test_multi_source_corroboration_and_no_source_authority_switch():
    rows = [chunk("S1", "supports", 0.7, "SRC_S1"), chunk("S2", "supports", 0.7, "SRC_S2"), chunk("C", "contradicts", 0.7, "SRC_C")]
    _, corroborated = run(rows)
    assert corroborated["resolution_status"] == "resolved_support_dominant"
    result, disabled = run(rows, switches={"no_source_authority"})
    assert disabled["resolution_status"] == "unresolved_equal_authority"
    trace = {item["component"]: item["call_count"] for item in result["component_trace"]}
    assert trace["conflict_authority_comparison"] == 0


def test_query_plan_contains_all_structured_queries_and_unresolved_requires_hitl():
    result, resolution = run([chunk("S", "supports", 0.8, "SRC_ONLY"), chunk("C", "contradicts", 0.8, "SRC_ONLY")])
    plan = result["retrieval_results"]["conflict_query_plans"][0]
    assert all(plan[key] for key in ("support_query", "contradiction_query", "authority_query", "freshness_query"))
    assert resolution["plan_valid"] is False
    assert resolution["requires_human_confirmation"] is True
