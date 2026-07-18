from fire_agent_demo.runtime.stages.decision.escp.retrieval_controller import RetrievalExecutionController
from fire_agent_demo.runtime.stages.decision.escp.retrieval_levels import execute_retrieval_level


CHUNKS = [
    {"chunk_id": "E_POWER", "text": "electrical fire power isolation procedure", "source_id": "S1", "topics": ["power"]},
    {"chunk_id": "E_ROUTE", "text": "smoke evacuation route guidance", "source_id": "S2", "topics": ["route"]},
    {"chunk_id": "E_CONTRA", "text": "contradicts unsafe power advice", "source_id": "S3", "authority_score": 0.8},
]


def run(level, **context):
    return execute_retrieval_level(
        level, {"scenario": "electrical fire smoke power route"}, ["power"], ["C1"],
        {"evidence_chunks": CHUNKS}, {"top_k": 3, "dense_provider": "mock", "reranker_provider": "mock"}, context,
    )


def calls(result):
    return {item["component"]: item["call_count"] for item in result["component_trace"]}


def test_r0_uses_only_approved_applicable_rules_and_never_calls_retrieval():
    result = execute_retrieval_level(
        "R0", {"scenario": "small fire"}, ["fire"], [], {"evidence_chunks": CHUNKS}, {},
        {"rules": [{"rule_id": "R_OK", "topics": ["fire"], "review_status": "approved", "applicability": {"applicable": True}}]},
    )
    assert result["retrieval_results"]["rule_support_sufficient"] is True
    assert result["cost"]["retrieval_calls"] == 0
    assert calls(result)["bm25"] == calls(result)["dense"] == 0


def test_r0_insufficient_rule_support_is_degraded_for_escalation():
    result = execute_retrieval_level("R0", {"scenario": "fire"}, ["power"], [], {}, {}, {"rules": []})
    assert result["retrieval_results"]["rule_support_sufficient"] is False
    assert "critical_rule_support_insufficient_for_R0" in result["degradation_reasons"]


def test_r1_is_bm25_only_and_r2_is_real_dense_fusion():
    r1 = run("R1")
    r2 = run("R2")
    assert calls(r1)["bm25"] == 1
    assert all(calls(r1)[name] == 0 for name in ("dense", "ppr", "hierarchy", "reranker"))
    assert calls(r2)["bm25"] == calls(r2)["dense"] == calls(r2)["fusion"] == 1
    assert r2["retrieval_results"]["dense_manifest"]["provider"] == "mock"
    assert r2["index_fingerprints"]["dense"]["provider"] == "mock"


def test_r2_disabled_dense_is_degraded_not_disguised():
    result = execute_retrieval_level("R2", {"scenario": "fire"}, [], [], {"evidence_chunks": CHUNKS}, {"dense_provider": "disabled"}, {})
    assert calls(result)["dense"] == 0
    assert result["degraded_mode"] is True
    assert "dense_backend_disabled" in result["degradation_reasons"]


def test_r3_executes_ppr_graph_hierarchy_and_leaf_expansion():
    result = run("R3")
    assert all(calls(result)[name] == 1 for name in ("ppr", "graph_expansion", "hierarchy", "leaf_expansion"))
    assert result["retrieval_results"]["graph_personalized_rank_executed"] is True
    assert result["retrieval_results"]["hierarchy_hits"]


def test_r4_calls_backend_materializer_and_reconciliation():
    invoked = []
    def refresh(incident, context):
        invoked.append(incident)
        return {
            "dynamic_state_backend": "in_memory", "snapshot_timestamp": "2026-07-16T01:00:00+00:00",
            "temporal_observations": [{"observation_id": "OBS_NEW", "state_id": "STATE_NEW", "entity_id": "power", "status": "off"}],
            "materialized_current_state": {"power": {"state_id": "STATE_NEW", "observation_id": "OBS_NEW", "entity_id": "power", "status": "off"}},
            "state_reconciliation": [], "tool_results": {},
        }
    result = run("R4", refresh_fn=refresh, previous_tool_results={"materialized_current_state": {"power": {"state_id": "STATE_OLD"}}, "temporal_observations": [{"observation_id": "OBS_OLD"}]})
    assert len(invoked) == 1
    assert calls(result)["state_backend"] == 1
    assert calls(result)["observation_materialization"] == 1
    assert calls(result)["state_reconciliation"] == 1
    assert result["new_state_ids"] == ["STATE_NEW"]


def test_r5_executes_two_conflict_directed_queries():
    result = run("R5")
    data = result["retrieval_results"]
    assert calls(result)["conflict_support_retrieval"] == 1
    assert calls(result)["conflict_contradiction_retrieval"] == 1
    assert "C1" in data["conflict_query"]
    assert "support_side_results" in data and "contradiction_side_results" in data


def test_round_limit_fails_closed_and_no_adaptive_executes_nothing():
    controller = RetrievalExecutionController(max_retrieval_rounds=1)
    result = controller.execute(
        initial_policy={"retrieval_level": "R1"}, initial_registry={"evidence_ids": []},
        retrieve=lambda *_: {"cost": {"retrieval_calls": 1}, "evidence_registry": {"evidence_ids": []}},
        replan=lambda _: {"verification_result": {"plan_valid": False}},
    )
    assert result["fail_closed"] is True
    disabled = controller.execute(initial_policy={"retrieval_level": "R3"}, initial_registry={}, retrieve=lambda *_: (_ for _ in ()).throw(AssertionError()), replan=lambda _: {}, disabled=True)
    assert disabled["rounds"] == []
