"""Tests for full-pipeline module latency timing."""

from __future__ import annotations

from fire_agent_demo.runtime.pipeline.orchestrator import TIMED_MODULE_KEYS, run_full_pipeline
from fire_agent_demo.runtime.pipeline.timing import stage_timer


def test_stage_timer_records_milliseconds():
    timing: dict[str, float] = {}
    with stage_timer(timing, "demo"):
        _ = sum(range(1000))
    assert "demo" in timing
    assert timing["demo"] >= 0.0


def test_full_pipeline_records_all_module_latencies():
    result = run_full_pipeline(
        "购物中心三楼电气间起火，浓烟较大，疑似有人被困。",
        agent_brain_mode="deterministic",
    )
    timing = result["timing"]
    module_latency = timing["module_latency_ms"]
    assert timing["end_to_end_latency_ms"] > 0.0
    for key in TIMED_MODULE_KEYS:
        assert key in module_latency, f"missing timed module: {key}"
        assert module_latency[key] >= 0.0

    # Core always-executed stages must have real (non-zero) timing.
    for key in (
        "input_canonicalizer",
        "incident_parsing",
        "safe_router",
        "risk_assessment",
        "evidence_registry",
        "agent_brain",
        "deterministic_composer",
        "safety_checker",
        "hitl_gate",
        "final_gate",
    ):
        assert module_latency[key] > 0.0, f"expected real timing for {key}"

    # end_to_end covers at least the slowest module.
    assert timing["end_to_end_latency_ms"] >= max(module_latency.values())

    # execution_trace layers are merged into module_latency_ms.
    for entry in result["execution_trace"]:
        mid = entry.get("module_id")
        if mid:
            assert mid in module_latency
            assert module_latency[mid] == float(entry.get("latency_ms") or 0.0)


def test_ablated_modules_record_zero_latency():
    result = run_full_pipeline(
        "购物中心三楼电气间起火，浓烟较大，疑似有人被困。",
        agent_brain_mode="deterministic",
        disabled_modules={"risk_assessment", "agent_brain", "safety_checker", "hitl_gate"},
    )
    module_latency = result["timing"]["module_latency_ms"]
    assert module_latency["risk_assessment"] == 0.0
    assert module_latency["agent_brain"] == 0.0
    assert module_latency["safety_checker"] == 0.0
    assert module_latency["hitl_gate"] == 0.0
    assert module_latency["deterministic_composer"] > 0.0
    assert module_latency["final_gate"] > 0.0
    # Non-ablated stages still timed.
    assert module_latency["input_canonicalizer"] > 0.0
    assert module_latency["safe_router"] > 0.0
