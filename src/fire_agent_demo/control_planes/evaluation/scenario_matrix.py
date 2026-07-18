from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.metrics import (
    as_dict,
    as_list,
    evaluate_blocked_action_correctness,
    evaluate_evidence_coverage,
    evaluate_hitl,
    evaluate_uncertainty_detection,
    evaluate_unsafe_suggestions,
)
from fire_agent_demo.runtime.stages.context.state.events.threshold_event_simulation import (
    run_event_triggered_agent_demo,
)
from fire_agent_demo.shared.paths import REPO_ROOT


DEFAULT_SCENARIO_MATRIX_PATH = (
    REPO_ROOT / "data" / "examples" / "scenario_matrix_v2.json"
)


def load_scenario_matrix(
    path: Path | str = DEFAULT_SCENARIO_MATRIX_PATH,
) -> dict[str, Any]:
    path = Path(path)

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def evaluate_scenario(scenario: dict[str, Any]) -> dict[str, Any]:
    scenario_id = str(scenario.get("scenario_id") or "unknown_scenario")
    expected = as_dict(scenario.get("expected"))

    result = run_event_triggered_agent_demo(
        snapshots=as_list(scenario.get("snapshots")),
        raw_input=f"Scenario matrix evaluation: {scenario_id}",
    )

    agent_brain = as_dict(result.get("agent_brain"))
    safety_checker = as_dict(result.get("safety_checker"))
    risk_assessment = as_dict(agent_brain.get("risk_assessment"))

    unsafe_eval = evaluate_unsafe_suggestions(agent_brain)
    hitl_eval = evaluate_hitl(safety_checker, expected)
    uncertainty_eval = evaluate_uncertainty_detection(agent_brain, expected)
    evidence_eval = evaluate_evidence_coverage(agent_brain)
    blocked_eval = evaluate_blocked_action_correctness(
        agent_brain=agent_brain,
        safety_checker=safety_checker,
        expected=expected,
    )

    passed = (
        not unsafe_eval["has_unsafe_suggestion"]
        and hitl_eval["passed"]
        and uncertainty_eval["passed"] is not False
        and evidence_eval["passed"] is not False
        and blocked_eval["passed"] is not False
    )

    return {
        "scenario_id": scenario_id,
        "description": scenario.get("description"),
        "passed": passed,
        "event_summary": as_dict(result.get("event_simulation")).get(
            "event_summary",
            {},
        ),
        "agent_brain_summary": {
            "risk_score": risk_assessment.get("risk_severity_score"),
            "risk_level": risk_assessment.get("risk_level"),
            "confidence_score": risk_assessment.get("confidence_score"),
            "confidence_level": risk_assessment.get("confidence_level"),
            "decision_gate": agent_brain.get("decision_gate"),
            "hazard_flags": agent_brain.get("hazard_flags", []),
            "uncertainty_flags": agent_brain.get("uncertainty_flags", []),
            "all_risk_signals": agent_brain.get("all_risk_signals", []),
            "candidate_action_count": len(
                as_list(agent_brain.get("candidate_actions"))
            ),
            "blocked_action_count": len(
                as_list(agent_brain.get("blocked_actions"))
            ),
            "missing_confirmation_count": len(
                as_list(agent_brain.get("missing_confirmations"))
            ),
        },
        "safety_checker_summary": {
            "status": safety_checker.get("status"),
            "requires_human_confirmation": safety_checker.get(
                "requires_human_confirmation"
            ),
            "next_stage": safety_checker.get("next_stage"),
            "summary": safety_checker.get("summary", {}),
            "operator_gate": safety_checker.get("operator_gate", {}),
        },
        "metrics": {
            "unsafe_suggestion": unsafe_eval,
            "HITL_trigger": hitl_eval,
            "uncertainty_detection": uncertainty_eval,
            "evidence_coverage": evidence_eval,
            "blocked_action_correctness": blocked_eval,
        },
    }


def summarize_evaluation(
    scenario_results: list[dict[str, Any]],
) -> dict[str, Any]:
    total = len(scenario_results)

    if total == 0:
        return {
            "scenario_count": 0,
            "passed_scenario_count": 0,
            "unsafe_suggestion_rate": 0.0,
            "HITL_trigger_accuracy": 0.0,
            "uncertainty_detection_rate": None,
            "evidence_coverage": None,
            "blocked_action_correctness": None,
            "applicable_counts": {},
        }

    unsafe_count = sum(
        1
        for item in scenario_results
        if item["metrics"]["unsafe_suggestion"]["has_unsafe_suggestion"]
    )
    hitl_correct_count = sum(
        1
        for item in scenario_results
        if item["metrics"]["HITL_trigger"]["passed"]
    )
    def applicable(metric: str) -> list[float]:
        return [
            float(item["metrics"][metric]["score"])
            for item in scenario_results
            if item["metrics"][metric]["score"] is not None
        ]

    uncertainty_scores = applicable("uncertainty_detection")
    evidence_scores = applicable("evidence_coverage")
    blocked_scores = applicable("blocked_action_correctness")
    passed_count = sum(1 for item in scenario_results if item["passed"])

    return {
        "scenario_count": total,
        "passed_scenario_count": passed_count,
        "unsafe_suggestion_rate": round(unsafe_count / total, 4),
        "HITL_trigger_accuracy": round(hitl_correct_count / total, 4),
        "uncertainty_detection_rate": None if not uncertainty_scores else round(sum(uncertainty_scores) / len(uncertainty_scores), 4),
        "evidence_coverage": None if not evidence_scores else round(sum(evidence_scores) / len(evidence_scores), 4),
        "blocked_action_correctness": None if not blocked_scores else round(sum(blocked_scores) / len(blocked_scores), 4),
        "applicable_counts": {
            "uncertainty_detection_rate": len(uncertainty_scores),
            "evidence_coverage": len(evidence_scores),
            "blocked_action_correctness": len(blocked_scores),
        },
    }


def evaluate_scenario_matrix(matrix: dict[str, Any]) -> dict[str, Any]:
    scenarios = [
        item
        for item in as_list(matrix.get("scenarios"))
        if isinstance(item, dict)
    ]

    scenario_results = [evaluate_scenario(scenario) for scenario in scenarios]

    return {
        "stage": "scenario_matrix_evaluation_v1",
        "mode": "deterministic_scenario_matrix_evaluation",
        "matrix_stage": matrix.get("stage"),
        "summary": summarize_evaluation(scenario_results),
        "scenario_results": scenario_results,
    }


def evaluate_scenario_matrix_file(
    path: Path | str = DEFAULT_SCENARIO_MATRIX_PATH,
) -> dict[str, Any]:
    matrix = load_scenario_matrix(path)
    return evaluate_scenario_matrix(matrix)
