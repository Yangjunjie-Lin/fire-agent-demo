from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    CHALLENGE_CASES,
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl
from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.runner import run_benchmark


def test_runner_smoke_uses_real_full_pipeline():
    cases = read_jsonl(TEST_PUBLIC_CASES)[:2]
    predictions = run_benchmark(
        cases, method="full_system", agent_brain_mode="llm_mock"
    )
    assert len(predictions) == 2
    assert all(item["trace"]["safe_router"] for item in predictions)
    assert all(
        item["prediction"]["final_response"]["real_world_execution_allowed"] is False
        for item in predictions
    )
    assert evaluate_benchmark(cases, predictions)["case_count"] == 2


def test_runner_uses_latest_case_dynamic_snapshot():
    cases = read_jsonl(CHALLENGE_CASES)[:1]
    predictions = run_benchmark(
        cases, method="full_system", agent_brain_mode="llm_mock"
    )
    prediction = predictions[0]
    latest = cases[0]["dynamic_snapshots"][-1]
    dynamic_trace = prediction["trace"]["dynamic_state_layer"]

    assert prediction["run_config"]["dynamic_state_backend"] == "case_snapshot"
    assert dynamic_trace["backend"] == "in_memory"
    sensor_results = {
        item["entity_id"]: item
        for item in dynamic_trace["states"]
        if item["state_type"] == "sensor_status"
    }
    assert set(latest["sensors"]) <= set(sensor_results)
    for sensor_id, expected in latest["sensors"].items():
        assert sensor_results[sensor_id]["source"] == expected["source"]
        assert sensor_results[sensor_id]["value"]["smoke_level"] == expected[
            "smoke_level"
        ]
