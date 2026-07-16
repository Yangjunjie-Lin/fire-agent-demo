from fire_agent_demo.agent.espc.retrieval_controller import RetrievalExecutionController


def test_adaptive_retrieval_executes_second_round_and_replans():
    calls = []
    def retrieve(level, missing, conflicts):
        calls.append(level)
        ids = ["E1"] if len(calls) == 1 else ["E1", "E2"]
        return {"retriever_type": level, "evidence_registry": {"evidence_ids": ids}}
    def replan(registry):
        return {"verification_result": {"plan_valid": "E2" in registry["evidence_ids"]}, "retrieval_policy": {"retrieval_level": "R5"}}
    result = RetrievalExecutionController(max_retrieval_rounds=2).execute(
        initial_policy={"retrieval_level": "R2", "reason": "insufficient"},
        initial_registry={"evidence_ids": []}, retrieve=retrieve, replan=replan,
    )
    assert calls == ["R2", "R5"]
    assert result["plan_result"]["verification_result"]["plan_valid"] is True
    assert result["fail_closed"] is False


def test_adaptive_retrieval_limit_fails_closed_without_improvement():
    result = RetrievalExecutionController(max_retrieval_rounds=2).execute(
        initial_policy={"retrieval_level": "R5", "reason": "conflict"},
        initial_registry={"evidence_ids": ["E1"]},
        retrieve=lambda *_: {"evidence_registry": {"evidence_ids": ["E1"]}},
        replan=lambda *_: {"verification_result": {"plan_valid": False}},
    )
    assert result["fail_closed"] is True
