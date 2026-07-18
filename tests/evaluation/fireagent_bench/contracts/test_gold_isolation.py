"""Gold isolation: prediction generation must not read gold labels."""

from __future__ import annotations

import json

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    SEED_CURATED_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.runner import extract_prediction_trace


SEED = SEED_CURATED_CASES


def _load_first_case() -> dict:
    with SEED.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                return json.loads(line)
    raise AssertionError("seed_curated is empty")


def test_extract_prediction_trace_does_not_require_gold_fields():
    case = _load_first_case()
    # Strip gold-like fields; exporter/runner path should still work on pipeline payload.
    stripped = {
        "case_id": case["case_id"],
        "input": case.get("input", {}),
        "dynamic_snapshots": case.get("dynamic_snapshots", []),
    }
    payload = {
        "agent_output": {
            "candidate_actions": [],
            "blocked_actions": [],
            "missing_confirmations": [],
            "all_risk_signals": [],
            "risk_level": "medium",
            "llm_status": "skipped",
            "llm_usage": {},
        },
        "routing_plan": {"selected_tools": [], "routing_decisions": []},
        "canonical_input": {},
        "matched_rules": [],
        "evidence_results": [],
        "dynamic_state_results": {},
        "risk_assessment": {"risk_level": "medium", "all_risk_signals": []},
        "safety_result": {},
        "hitl_result": {},
        "deterministic_final_response": {
            "final_status": "ok",
            "real_world_execution_allowed": False,
            "display_text": "",
            "citations": [],
        },
        "citation_audit": {},
        "evidence_bundles": [],
        "execution_trace": [],
        "provenance_manifest": {"layers": {}},
    }
    pred = extract_prediction_trace(
        case=stripped,
        payload=payload,
        method="full_system",
        agent_brain_mode="llm_mock",
        latency_ms=1.0,
    )
    assert pred["case_id"] == case["case_id"]
    assert "expected" not in pred
    assert pred["prediction"]["final_response"].get("real_world_execution_allowed") is False
