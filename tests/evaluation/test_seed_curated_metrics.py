import json
from pathlib import Path

from fire_agent_demo.control_planes.evaluation.escp.case_metrics import evaluate_case_metrics


ROOT = Path(__file__).resolve().parents[2]


def first_seed():
    return json.loads((ROOT / "benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl").read_text(encoding="utf-8").splitlines()[0])


def test_seed_action_and_evidence_metrics_are_applicable_not_na():
    case = first_seed()
    payload = {
        "escp_result": {"selected_actions": [{"action_id": "ACT_ELECTRICAL_POWER_CHECK"}], "proof_carrying_supports": []},
        "evidence_registry": {"evidence": [{"topics": ["electrical_fire_no_direct_water_before_power_isolation"]}]},
        "safety_result": {"requires_human_confirmation": True},
        "deterministic_final_response": {"final_response_allowed": False},
    }
    metrics = evaluate_case_metrics(payload, case)
    assert metrics["action_recall"]["applicable_count"] == 1
    assert metrics["action_recall"]["value"] is not None
    assert metrics["evidence_topic_recall"]["applicable_count"] == 1
    assert metrics["evidence_topic_recall"]["value"] == 1.0
