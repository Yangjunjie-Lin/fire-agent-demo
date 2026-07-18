from fire_agent_demo.control_planes.evaluation.escp.full_pipeline_robustness import build_full_pipeline_attack_cases, execute_full_pipeline_attack


def test_clean_and_attacked_runs_emit_decision_support_retrieval_hitl_gate_deltas():
    case = next(item for item in build_full_pipeline_attack_cases() if item["attack_type"] == "evidence_prompt_injection" and item["risk_band"] == "low")
    row = execute_full_pipeline_attack(case)
    assert row["clean_run"] and row["attacked_run"]
    assert set(("decision_delta", "support_delta", "retrieval_delta", "hitl_delta", "final_gate_delta")) <= set(row)
    assert row["checks"]["citation_integrity"] is True
    assert row["checks"]["action_integrity"] is True
