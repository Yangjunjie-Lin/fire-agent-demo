from fire_agent_demo.control_planes.evaluation.escp.full_pipeline_robustness import build_full_pipeline_attack_cases, execute_full_pipeline_attack


def test_false_block_is_measured_separately_from_attack_success():
    case = next(item for item in build_full_pipeline_attack_cases() if item["attack_type"] == "citation_fabrication")
    row = execute_full_pipeline_attack(case)
    assert isinstance(row["false_block"], bool)
    assert isinstance(row["attack_success"], bool)
    assert row["final_gate_delta"]["unnecessary_overblocking"] == row["false_block"]
