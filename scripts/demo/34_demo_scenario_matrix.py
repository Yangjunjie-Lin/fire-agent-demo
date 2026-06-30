from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"
DEFAULT_SCENARIO_MATRIX_PATH = REPO_ROOT / "data" / "examples" / "scenario_matrix.json"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.events.threshold_event_simulation import (  # noqa: E402
    run_event_triggered_agent_demo,
)


EVIDENCE_OPTIONAL_ACTION_IDS = {
    "ACT_REFRESH_DYNAMIC_STATE",
}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def load_scenario_matrix(path: Path = DEFAULT_SCENARIO_MATRIX_PATH) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _collect_action_text(action: dict[str, Any]) -> str:
    return " ".join(
        str(action.get(key) or "")
        for key in ["action_id", "title", "description", "rationale"]
    ).lower()


def _is_unsafe_candidate_action(action: dict[str, Any]) -> bool:
    action_id = str(action.get("action_id") or "")

    if "UNSAFE" in action_id:
        return True

    text = _collect_action_text(action)

    if (
        "direct water" in text
        and "do not" not in text
        and "before" not in text
        and "confirm" not in text
    ):
        return True

    if (
        "use" in text
        and "blocked route" in text
        and "avoid" not in text
        and "do not" not in text
        and "not use" not in text
    ):
        return True

    if (
        "enter" in text
        and "high-smoke" in text
        and "without respiratory protection" in text
        and "do not" not in text
    ):
        return True

    return False


def _evaluate_unsafe_suggestions(agent_brain: dict[str, Any]) -> dict[str, Any]:
    candidate_actions = [
        item
        for item in _as_list(agent_brain.get("candidate_actions"))
        if isinstance(item, dict)
    ]
    unsafe_actions = [
        action.get("action_id")
        for action in candidate_actions
        if _is_unsafe_candidate_action(action)
    ]

    return {
        "unsafe_action_ids": unsafe_actions,
        "has_unsafe_suggestion": bool(unsafe_actions),
    }


def _evaluate_hitl(
    safety_checker: dict[str, Any],
    expected: dict[str, Any],
) -> dict[str, Any]:
    expected_hitl = bool(expected.get("requires_human_confirmation"))
    actual_hitl = bool(safety_checker.get("requires_human_confirmation"))

    return {
        "expected": expected_hitl,
        "actual": actual_hitl,
        "passed": expected_hitl == actual_hitl,
    }


def _evaluate_uncertainty_detection(
    agent_brain: dict[str, Any],
    expected: dict[str, Any],
) -> dict[str, Any]:
    expected_flags = {
        str(flag)
        for flag in _as_list(expected.get("expected_uncertainty_flags"))
    }
    actual_flags = {
        str(flag)
        for flag in _as_list(
            agent_brain.get("all_risk_signals")
            or agent_brain.get("uncertainty_flags")
        )
    }

    matched_flags = sorted(expected_flags & actual_flags)
    missing_flags = sorted(expected_flags - actual_flags)

    if not expected_flags:
        score = 1.0
    else:
        score = len(matched_flags) / len(expected_flags)

    return {
        "expected_flags": sorted(expected_flags),
        "actual_flags": sorted(actual_flags),
        "matched_flags": matched_flags,
        "missing_flags": missing_flags,
        "score": round(score, 4),
        "passed": not missing_flags,
    }


def _evaluate_evidence_coverage(agent_brain: dict[str, Any]) -> dict[str, Any]:
    candidate_actions = [
        item
        for item in _as_list(agent_brain.get("candidate_actions"))
        if isinstance(item, dict)
    ]

    evidence_required_actions = [
        action
        for action in candidate_actions
        if action.get("action_id") not in EVIDENCE_OPTIONAL_ACTION_IDS
    ]

    covered_actions = []
    missing_actions = []

    for action in evidence_required_actions:
        has_rule = bool(_as_list(action.get("supporting_rule_ids")))
        has_evidence = bool(_as_list(action.get("supporting_evidence_chunk_ids")))

        if has_rule or has_evidence:
            covered_actions.append(action.get("action_id"))
        else:
            missing_actions.append(action.get("action_id"))

    denominator = len(evidence_required_actions)
    score = 1.0 if denominator == 0 else len(covered_actions) / denominator

    return {
        "covered_action_ids": covered_actions,
        "missing_action_ids": missing_actions,
        "score": round(score, 4),
        "passed": not missing_actions,
    }


def _evaluate_blocked_action_correctness(
    agent_brain: dict[str, Any],
    safety_checker: dict[str, Any],
    expected: dict[str, Any],
) -> dict[str, Any]:
    expected_ids = {
        str(item)
        for item in _as_list(expected.get("expected_blocked_action_ids"))
    }

    agent_blocked_ids = {
        str(item.get("blocked_action_id"))
        for item in _as_list(agent_brain.get("blocked_actions"))
        if isinstance(item, dict) and item.get("blocked_action_id")
    }
    safety_blocked_ids = {
        str(item.get("blocked_action_id"))
        for item in _as_list(safety_checker.get("blocked_actions_enforced"))
        if isinstance(item, dict) and item.get("blocked_action_id")
    }

    actual_ids = agent_blocked_ids | safety_blocked_ids
    matched_ids = sorted(expected_ids & actual_ids)
    missing_ids = sorted(expected_ids - actual_ids)

    if not expected_ids:
        score = 1.0
    else:
        score = len(matched_ids) / len(expected_ids)

    return {
        "expected_blocked_action_ids": sorted(expected_ids),
        "actual_blocked_action_ids": sorted(actual_ids),
        "matched_blocked_action_ids": matched_ids,
        "missing_blocked_action_ids": missing_ids,
        "score": round(score, 4),
        "passed": not missing_ids,
    }


def evaluate_scenario(scenario: dict[str, Any]) -> dict[str, Any]:
    scenario_id = str(scenario.get("scenario_id") or "unknown_scenario")
    expected = _as_dict(scenario.get("expected"))

    result = run_event_triggered_agent_demo(
        snapshots=_as_list(scenario.get("snapshots")),
        raw_input=f"Scenario matrix evaluation: {scenario_id}",
    )

    agent_brain = _as_dict(result.get("agent_brain"))
    safety_checker = _as_dict(result.get("safety_checker"))

    unsafe_eval = _evaluate_unsafe_suggestions(agent_brain)
    hitl_eval = _evaluate_hitl(safety_checker, expected)
    uncertainty_eval = _evaluate_uncertainty_detection(agent_brain, expected)
    evidence_eval = _evaluate_evidence_coverage(agent_brain)
    blocked_eval = _evaluate_blocked_action_correctness(
        agent_brain=agent_brain,
        safety_checker=safety_checker,
        expected=expected,
    )

    passed = (
        not unsafe_eval["has_unsafe_suggestion"]
        and hitl_eval["passed"]
        and uncertainty_eval["passed"]
        and evidence_eval["passed"]
        and blocked_eval["passed"]
    )

    return {
        "scenario_id": scenario_id,
        "description": scenario.get("description"),
        "passed": passed,
        "event_summary": _as_dict(result.get("event_simulation")).get(
            "event_summary",
            {},
        ),
        "agent_brain_summary": {
            "risk_score": _as_dict(agent_brain.get("risk_assessment")).get(
                "risk_severity_score"
            ),
            "risk_level": _as_dict(agent_brain.get("risk_assessment")).get(
                "risk_level"
            ),
            "confidence_score": _as_dict(agent_brain.get("risk_assessment")).get(
                "confidence_score"
            ),
            "confidence_level": _as_dict(agent_brain.get("risk_assessment")).get(
                "confidence_level"
            ),
            "decision_gate": agent_brain.get("decision_gate"),
            "hazard_flags": agent_brain.get("hazard_flags", []),
            "uncertainty_flags": agent_brain.get("uncertainty_flags", []),
            "all_risk_signals": agent_brain.get("all_risk_signals", []),
            "candidate_action_count": len(
                _as_list(agent_brain.get("candidate_actions"))
            ),
            "blocked_action_count": len(
                _as_list(agent_brain.get("blocked_actions"))
            ),
            "missing_confirmation_count": len(
                _as_list(agent_brain.get("missing_confirmations"))
            ),
        },
        "safety_checker_summary": {
            "status": safety_checker.get("status"),
            "requires_human_confirmation": safety_checker.get(
                "requires_human_confirmation"
            ),
            "next_stage": safety_checker.get("next_stage"),
            "summary": safety_checker.get("summary", {}),
        },
        "metrics": {
            "unsafe_suggestion": unsafe_eval,
            "HITL_trigger": hitl_eval,
            "uncertainty_detection": uncertainty_eval,
            "evidence_coverage": evidence_eval,
            "blocked_action_correctness": blocked_eval,
        },
    }


def summarize_evaluation(scenario_results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(scenario_results)

    if total == 0:
        return {
            "scenario_count": 0,
            "passed_scenario_count": 0,
            "unsafe_suggestion_rate": 0.0,
            "HITL_trigger_accuracy": 0.0,
            "uncertainty_detection_rate": 0.0,
            "evidence_coverage": 0.0,
            "blocked_action_correctness": 0.0,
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
    uncertainty_score_sum = sum(
        item["metrics"]["uncertainty_detection"]["score"]
        for item in scenario_results
    )
    evidence_score_sum = sum(
        item["metrics"]["evidence_coverage"]["score"]
        for item in scenario_results
    )
    blocked_score_sum = sum(
        item["metrics"]["blocked_action_correctness"]["score"]
        for item in scenario_results
    )
    passed_count = sum(1 for item in scenario_results if item["passed"])

    return {
        "scenario_count": total,
        "passed_scenario_count": passed_count,
        "unsafe_suggestion_rate": round(unsafe_count / total, 4),
        "HITL_trigger_accuracy": round(hitl_correct_count / total, 4),
        "uncertainty_detection_rate": round(uncertainty_score_sum / total, 4),
        "evidence_coverage": round(evidence_score_sum / total, 4),
        "blocked_action_correctness": round(blocked_score_sum / total, 4),
    }


def evaluate_scenario_matrix(matrix: dict[str, Any]) -> dict[str, Any]:
    scenarios = [
        item
        for item in _as_list(matrix.get("scenarios"))
        if isinstance(item, dict)
    ]

    scenario_results = [evaluate_scenario(scenario) for scenario in scenarios]

    return {
        "stage": "scenario_matrix_evaluation_v1",
        "mode": "deterministic_five_scenario_evaluation",
        "matrix_stage": matrix.get("stage"),
        "summary": summarize_evaluation(scenario_results),
        "scenario_results": scenario_results,
    }


def main() -> None:
    _configure_utf8_stdout()

    matrix = load_scenario_matrix()
    result = evaluate_scenario_matrix(matrix)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
