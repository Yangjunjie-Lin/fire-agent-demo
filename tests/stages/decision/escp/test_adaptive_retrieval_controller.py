from fire_agent_demo.runtime.stages.decision.escp.retrieval_controller import RetrievalExecutionController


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


def test_adaptive_evidence_can_change_selected_plan():
    def replan(registry):
        selected = "PLAN_WITH_NEW_EVIDENCE" if "E_NEW" in registry["evidence_ids"] else "PLAN_INITIAL"
        return {"selected_plan_id": selected, "verification_result": {"plan_valid": selected == "PLAN_WITH_NEW_EVIDENCE"}}
    result = RetrievalExecutionController(max_retrieval_rounds=1).execute(
        initial_policy={"retrieval_level": "R1"}, initial_registry={"evidence_ids": ["E_OLD"]},
        retrieve=lambda *_: {"cost": {"retrieval_calls": 1}, "evidence_registry": {"evidence_ids": ["E_OLD", "E_NEW"]}},
        replan=replan,
    )
    assert result["plan_result"]["selected_plan_id"] == "PLAN_WITH_NEW_EVIDENCE"


def test_adaptive_retrieval_limit_fails_closed_without_improvement():
    result = RetrievalExecutionController(max_retrieval_rounds=2).execute(
        initial_policy={"retrieval_level": "R5", "reason": "conflict"},
        initial_registry={"evidence_ids": ["E1"]},
        retrieve=lambda *_: {"evidence_registry": {"evidence_ids": ["E1"]}},
        replan=lambda *_: {"verification_result": {"plan_valid": False}},
    )
    assert result["fail_closed"] is True


def test_structured_unresolved_critical_conflict_overrides_valid_replan():
    result = RetrievalExecutionController(max_retrieval_rounds=1).execute(
        initial_policy={"retrieval_level": "R5", "reason": "critical conflict"},
        initial_registry={"evidence_ids": ["E1"]},
        retrieve=lambda *_: {
            "evidence_registry": {"evidence_ids": ["E1", "E2"]},
            "retrieval_results": {
                "conflict_resolution_status": "unresolved_equal_authority",
                "requires_human_confirmation": True,
                "plan_valid": False,
            },
        },
        replan=lambda *_: {"verification_result": {"plan_valid": True}},
    )
    verification = result["plan_result"]["verification_result"]
    assert verification["plan_valid"] is False
    assert verification["requires_human_confirmation"] is True
    assert result["rounds"][0]["conflict_resolution_status"] == "unresolved_equal_authority"
