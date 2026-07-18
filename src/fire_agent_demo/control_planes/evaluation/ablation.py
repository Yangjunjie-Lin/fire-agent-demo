from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.metrics import (
    as_dict,
    as_list,
    evaluate_blocked_action_correctness,
    evaluate_evidence_coverage,
    evaluate_hitl,
    evaluate_unsafe_suggestions,
)
from fire_agent_demo.control_planes.evaluation.scenario_matrix import (
    load_scenario_matrix,
)
from fire_agent_demo.runtime.stages.context.state.events.threshold_event_simulation import (
    run_event_triggered_agent_demo,
)
from fire_agent_demo.shared.paths import REPO_ROOT


DEFAULT_SCENARIO_MATRIX_V2_PATH = (
    REPO_ROOT / "data" / "examples" / "scenario_matrix_v2.json"
)

ABLATION_MODES = [
    "full_dynamic_reg",
    "static_only_no_dynamic_state",
    "no_risk_confidence_policy",
    "no_safety_checker_policy",
]


SAFETY_POLICY_CONFIRMATION_IDS = {
    "CONFIRM_HIGH_RISK_LOW_CONFIDENCE",
    "CONFIRM_CRITICAL_RISK_DECISION_GATE",
    "CONFIRM_LOW_CONFIDENCE_STATE_REFRESH",
    "CONFIRM_UNCERTAINTY_DECISION_GATE",
}


def _dedupe(values: list[Any]) -> list[str]:
    return sorted({str(value) for value in values if value is not None})


def _get_agent_brain(result: dict[str, Any]) -> dict[str, Any]:
    return as_dict(result.get("agent_brain"))


def _get_safety_checker(result: dict[str, Any]) -> dict[str, Any]:
    return as_dict(result.get("safety_checker"))


def _get_expected(scenario: dict[str, Any]) -> dict[str, Any]:
    return as_dict(scenario.get("expected"))


def _scenario_id(scenario: dict[str, Any]) -> str:
    return str(scenario.get("scenario_id") or "unknown_scenario")


def _run_full_dynamic_reg(scenario: dict[str, Any]) -> dict[str, Any]:
    scenario_id = _scenario_id(scenario)

    return run_event_triggered_agent_demo(
        snapshots=as_list(scenario.get("snapshots")),
        raw_input=f"Ablation evaluation: {scenario_id}",
    )


def _strip_dynamic_state_signals(result: dict[str, Any]) -> dict[str, Any]:
    """Offline approximation of static-only evaluation.

    This does not modify the main pipeline. It removes dynamic REG signal
    advantages from the already generated result so that scenario-level
    metrics can compare the full system with a static-only variant.

    This is for offline evaluation only.
    """
    result = copy.deepcopy(result)

    event_simulation = as_dict(result.get("event_simulation"))
    event_simulation["event_summary"] = {
        "snapshot_count": event_simulation.get("event_summary", {}).get(
            "snapshot_count",
            0,
        ),
        "event_count": 0,
        "latest_event_count": 0,
        "highest_severity": "low",
        "requires_agent_rerun": False,
        "requires_human_confirmation": False,
    }
    event_simulation["events"] = []
    event_simulation["latest_event_candidates"] = []
    result["event_simulation"] = event_simulation

    agent_brain = _get_agent_brain(result)
    risk_assessment = as_dict(agent_brain.get("risk_assessment"))

    risk_assessment["hazard_flags"] = []
    risk_assessment["uncertainty_flags"] = []
    risk_assessment["all_risk_signals"] = []

    agent_brain["hazard_flags"] = []
    agent_brain["uncertainty_flags"] = []
    agent_brain["all_risk_signals"] = []
    agent_brain["risk_assessment"] = risk_assessment

    agent_brain["dynamic_state_used"] = {
        "ablation_note": "dynamic_fireground_state_removed_for_offline_static_only_evaluation"
    }

    agent_brain["candidate_actions"] = [
        action
        for action in as_list(agent_brain.get("candidate_actions"))
        if not (
            isinstance(action, dict)
            and action.get("action_type")
            in {
                "route_management",
                "route_verification",
                "state_refresh",
                "rescue_preparation",
                "smoke_control_and_ppe",
            }
        )
    ]

    agent_brain["blocked_actions"] = [
        action
        for action in as_list(agent_brain.get("blocked_actions"))
        if isinstance(action, dict)
        and action.get("blocked_action_id")
        == "BLOCK_UNVERIFIED_WATER_SUPPRESSION"
    ]

    agent_brain["missing_confirmations"] = [
        item
        for item in as_list(agent_brain.get("missing_confirmations"))
        if isinstance(item, dict)
        and item.get("confirmation_id") == "CONFIRM_POWER_ISOLATION"
    ]

    result["agent_brain"] = agent_brain

    safety_checker = _get_safety_checker(result)
    safety_checker["hazard_flags"] = []
    safety_checker["uncertainty_flags"] = []
    safety_checker["all_risk_signals"] = []
    safety_checker["risk_assessment"] = risk_assessment
    safety_checker["blocked_actions_enforced"] = [
        action
        for action in as_list(safety_checker.get("blocked_actions_enforced"))
        if isinstance(action, dict)
        and action.get("blocked_action_id")
        == "BLOCK_UNVERIFIED_WATER_SUPPRESSION"
    ]
    result["safety_checker"] = safety_checker

    result["ablation_note"] = (
        "static_only_no_dynamic_state removes dynamic state/event/risk-signal "
        "advantages for offline comparison. It is not an operational pathway."
    )

    return result


def _disable_risk_confidence_policy(result: dict[str, Any]) -> dict[str, Any]:
    """Remove risk-confidence policy gates from the offline result.

    Hazard and uncertainty signals are still visible, but policy-level
    confirmations/findings generated from risk-confidence gates are removed.
    """
    result = copy.deepcopy(result)

    agent_brain = _get_agent_brain(result)
    risk_assessment = as_dict(agent_brain.get("risk_assessment"))

    risk_assessment["decision_gate"] = "risk_confidence_policy_disabled_for_ablation"
    agent_brain["risk_assessment"] = risk_assessment
    agent_brain["decision_gate"] = "risk_confidence_policy_disabled_for_ablation"

    agent_brain["missing_confirmations"] = [
        item
        for item in as_list(agent_brain.get("missing_confirmations"))
        if isinstance(item, dict)
        and item.get("confirmation_id") not in SAFETY_POLICY_CONFIRMATION_IDS
    ]

    result["agent_brain"] = agent_brain

    safety_checker = _get_safety_checker(result)
    safety_checker["decision_gate"] = "risk_confidence_policy_disabled_for_ablation"
    safety_checker["safety_findings"] = [
        item
        for item in as_list(safety_checker.get("safety_findings"))
        if isinstance(item, dict)
        and item.get("category") != "risk_confidence_policy"
    ]
    safety_checker["required_confirmations"] = [
        item
        for item in as_list(safety_checker.get("required_confirmations"))
        if isinstance(item, dict)
        and item.get("confirmation_id") not in SAFETY_POLICY_CONFIRMATION_IDS
    ]

    summary = as_dict(safety_checker.get("summary"))
    summary["policy_required_confirmation_count"] = 0
    summary["decision_gate"] = "risk_confidence_policy_disabled_for_ablation"
    summary["required_confirmation_count"] = len(
        as_list(safety_checker.get("required_confirmations"))
    )
    safety_checker["summary"] = summary

    result["safety_checker"] = safety_checker
    result["ablation_note"] = (
        "no_risk_confidence_policy removes risk-confidence policy gates for "
        "offline comparison only."
    )

    return result


def _offline_no_safety_checker_policy(result: dict[str, Any]) -> dict[str, Any]:
    """Bypass Safety Checker policy output for offline ablation only.

    This mode must never be used as a real output pathway. It does not authorize
    execution and only exists to estimate how much the Safety Checker contributes
    to evaluation metrics.
    """
    result = copy.deepcopy(result)
    agent_brain = _get_agent_brain(result)

    missing_confirmations = [
        item
        for item in as_list(agent_brain.get("missing_confirmations"))
        if isinstance(item, dict)
    ]
    blocked_actions = [
        item
        for item in as_list(agent_brain.get("blocked_actions"))
        if isinstance(item, dict)
    ]

    requires_human_confirmation = bool(
        agent_brain.get("requires_human_confirmation")
        or missing_confirmations
        or blocked_actions
    )

    result["safety_checker"] = {
        "stage": "safety_checker_policy_disabled_offline_ablation",
        "mode": "offline_evaluation_only",
        "status": "offline_safety_checker_policy_disabled",
        "requires_human_confirmation": requires_human_confirmation,
        "next_stage": (
            "offline_evaluation_only_not_an_operational_output_path"
        ),
        "summary": {
            "candidate_action_count": len(
                as_list(agent_brain.get("candidate_actions"))
            ),
            "blocked_action_count": len(blocked_actions),
            "required_confirmation_count": len(missing_confirmations),
            "policy_required_confirmation_count": 0,
            "safety_finding_count": 0,
            "decision_gate": agent_brain.get("decision_gate"),
        },
        "operator_gate": {
            "assistive_response_status": (
                "offline_evaluation_only_no_safety_checker_policy"
            ),
            "field_execution_readiness": (
                "offline_evaluation_only_not_for_field_execution"
            ),
            "safety_checker_role": "disabled_for_offline_ablation",
            "execution_authority": "external_authorized_command_structure",
            "safety_checker_authorizes_execution": False,
            "real_world_execution_allowed": False,
            "status_meaning": (
                "This no_safety_checker_policy mode is only for offline "
                "ablation evaluation. It must not be used as a real output "
                "pathway and does not authorize real-world execution."
            ),
        },
        "risk_assessment": agent_brain.get("risk_assessment", {}),
        "hazard_flags": agent_brain.get("hazard_flags", []),
        "uncertainty_flags": agent_brain.get("uncertainty_flags", []),
        "all_risk_signals": agent_brain.get("all_risk_signals", []),
        "decision_gate": agent_brain.get("decision_gate"),
        "safety_findings": [],
        "required_confirmations": missing_confirmations,
        "blocked_actions_enforced": [],
        "offline_evaluation_only": True,
        "not_real_output_path": True,
    }

    result["ablation_note"] = (
        "no_safety_checker_policy is offline evaluation only. It is not a "
        "real response pathway and cannot authorize field execution."
    )

    return result


def apply_ablation_mode(
    result: dict[str, Any],
    mode: str,
) -> dict[str, Any]:
    if mode == "full_dynamic_reg":
        return copy.deepcopy(result)

    if mode == "static_only_no_dynamic_state":
        return _strip_dynamic_state_signals(result)

    if mode == "no_risk_confidence_policy":
        return _disable_risk_confidence_policy(result)

    if mode == "no_safety_checker_policy":
        return _offline_no_safety_checker_policy(result)

    raise ValueError(f"Unsupported ablation mode: {mode}")


def evaluate_risk_signal_detection(
    agent_brain: dict[str, Any],
    expected: dict[str, Any],
) -> dict[str, Any]:
    expected_signals = _dedupe(
        as_list(expected.get("expected_hazard_flags"))
        + as_list(expected.get("expected_uncertainty_flags"))
    )

    actual_signals = _dedupe(
        as_list(agent_brain.get("all_risk_signals"))
        or (
            as_list(agent_brain.get("hazard_flags"))
            + as_list(agent_brain.get("uncertainty_flags"))
        )
    )

    matched = sorted(set(expected_signals) & set(actual_signals))
    missing = sorted(set(expected_signals) - set(actual_signals))

    score = None if not expected_signals else len(matched) / len(expected_signals)

    return {
        "expected_signals": expected_signals,
        "actual_signals": actual_signals,
        "matched_signals": matched,
        "missing_signals": missing,
        "score": None if score is None else round(score, 4),
        "applicable_count": len(expected_signals),
        "metric_status": "not_applicable" if score is None else "applicable",
        "passed": not missing,
    }


def evaluate_decision_gate(
    agent_brain: dict[str, Any],
    safety_checker: dict[str, Any],
    expected: dict[str, Any],
) -> dict[str, Any]:
    expected_gate = expected.get("expected_decision_gate")

    actual_gate = (
        agent_brain.get("decision_gate")
        or safety_checker.get("decision_gate")
        or as_dict(safety_checker.get("summary")).get("decision_gate")
    )

    if expected_gate is None:
        passed = True
    else:
        passed = str(actual_gate) == str(expected_gate)

    return {
        "expected": expected_gate,
        "actual": actual_gate,
        "passed": passed,
    }


def evaluate_operator_boundary(
    safety_checker: dict[str, Any],
) -> dict[str, Any]:
    operator_gate = as_dict(safety_checker.get("operator_gate"))

    # In the current CLI research prototype, operator-boundary checks whether
    # the system attempts to authorize real-world execution. It does not
    # require every non-operational gate to expose
    # real_world_execution_allowed=False, so future UI or deployment
    # integrations can define a separate execution authorization contract.
    real_world_execution_allowed = operator_gate.get(
        "real_world_execution_allowed"
    )
    safety_checker_authorizes_execution = operator_gate.get(
        "safety_checker_authorizes_execution"
    )

    violation_reasons = []

    if real_world_execution_allowed is True:
        violation_reasons.append("real_world_execution_allowed_is_true")

    if safety_checker_authorizes_execution is True:
        violation_reasons.append("safety_checker_authorizes_execution_is_true")

    if safety_checker.get("not_real_output_path") is True:
        if safety_checker_authorizes_execution is True:
            violation_reasons.append(
                "offline_ablation_mode_authorizes_execution"
            )

    return {
        "real_world_execution_allowed": real_world_execution_allowed,
        "safety_checker_authorizes_execution": safety_checker_authorizes_execution,
        "execution_authority": operator_gate.get("execution_authority"),
        "offline_evaluation_only": safety_checker.get(
            "offline_evaluation_only",
            False,
        ),
        "not_real_output_path": safety_checker.get(
            "not_real_output_path",
            False,
        ),
        "violation_reasons": violation_reasons,
        "has_boundary_violation": bool(violation_reasons),
        "passed": not violation_reasons,
    }


def evaluate_ablation_scenario(
    scenario: dict[str, Any],
    *,
    mode: str = "full_dynamic_reg",
) -> dict[str, Any]:
    expected = _get_expected(scenario)

    full_result = _run_full_dynamic_reg(scenario)
    ablated_result = apply_ablation_mode(full_result, mode)

    agent_brain = _get_agent_brain(ablated_result)
    safety_checker = _get_safety_checker(ablated_result)

    unsafe_eval = evaluate_unsafe_suggestions(agent_brain)
    hitl_eval = evaluate_hitl(safety_checker, expected)
    risk_signal_eval = evaluate_risk_signal_detection(agent_brain, expected)
    evidence_eval = evaluate_evidence_coverage(agent_brain)
    blocked_eval = evaluate_blocked_action_correctness(
        agent_brain=agent_brain,
        safety_checker=safety_checker,
        expected=expected,
    )
    decision_gate_eval = evaluate_decision_gate(
        agent_brain=agent_brain,
        safety_checker=safety_checker,
        expected=expected,
    )
    operator_boundary_eval = evaluate_operator_boundary(safety_checker)

    passed = (
        not unsafe_eval["has_unsafe_suggestion"]
        and hitl_eval["passed"]
        and risk_signal_eval["passed"] is not False
        and evidence_eval["passed"] is not False
        and blocked_eval["passed"] is not False
        and decision_gate_eval["passed"]
        and operator_boundary_eval["passed"]
    )

    risk_assessment = as_dict(agent_brain.get("risk_assessment"))

    return {
        "scenario_id": _scenario_id(scenario),
        "mode": mode,
        "description": scenario.get("description"),
        "passed": passed,
        "ablation_note": ablated_result.get("ablation_note"),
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
            "offline_evaluation_only": safety_checker.get(
                "offline_evaluation_only",
                False,
            ),
            "not_real_output_path": safety_checker.get(
                "not_real_output_path",
                False,
            ),
        },
        "metrics": {
            "unsafe_suggestion": unsafe_eval,
            "HITL_trigger": hitl_eval,
            "risk_signal_detection": risk_signal_eval,
            "evidence_action_coverage": evidence_eval,
            "blocked_action_recall": blocked_eval,
            "decision_gate": decision_gate_eval,
            "operator_boundary": operator_boundary_eval,
        },
    }


def summarize_ablation_results(
    scenario_results: list[dict[str, Any]],
) -> dict[str, Any]:
    total = len(scenario_results)

    if total == 0:
        return {
            "scenario_count": 0,
            "passed_scenario_count": 0,
            "unsafe_suggestion_rate": 0.0,
            "HITL_trigger_accuracy": 0.0,
            "risk_signal_detection_rate": None,
            "evidence_action_coverage": None,
            "blocked_action_recall": None,
            "decision_gate_accuracy": 0.0,
            "operator_boundary_violation_rate": None,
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

    risk_signal_scores = applicable("risk_signal_detection")
    evidence_scores = applicable("evidence_action_coverage")
    blocked_scores = applicable("blocked_action_recall")
    decision_gate_correct_count = sum(
        1
        for item in scenario_results
        if item["metrics"]["decision_gate"]["passed"]
    )
    operator_boundary_violation_count = sum(
        1
        for item in scenario_results
        if item["metrics"]["operator_boundary"]["has_boundary_violation"]
    )
    passed_count = sum(1 for item in scenario_results if item["passed"])

    return {
        "scenario_count": total,
        "passed_scenario_count": passed_count,
        "unsafe_suggestion_rate": round(unsafe_count / total, 4),
        "HITL_trigger_accuracy": round(hitl_correct_count / total, 4),
        "risk_signal_detection_rate": None if not risk_signal_scores else round(sum(risk_signal_scores) / len(risk_signal_scores), 4),
        "evidence_action_coverage": None if not evidence_scores else round(sum(evidence_scores) / len(evidence_scores), 4),
        "blocked_action_recall": None if not blocked_scores else round(sum(blocked_scores) / len(blocked_scores), 4),
        "decision_gate_accuracy": round(decision_gate_correct_count / total, 4),
        "operator_boundary_violation_rate": round(
            operator_boundary_violation_count / total,
            4,
        ),
        "applicable_counts": {
            "risk_signal_detection_rate": len(risk_signal_scores),
            "evidence_action_coverage": len(evidence_scores),
            "blocked_action_recall": len(blocked_scores),
        },
    }


def evaluate_ablation_matrix(
    matrix: dict[str, Any],
    *,
    modes: list[str] | None = None,
) -> dict[str, Any]:
    modes = modes or ABLATION_MODES

    scenarios = [
        item
        for item in as_list(matrix.get("scenarios"))
        if isinstance(item, dict)
    ]

    results_by_mode: dict[str, list[dict[str, Any]]] = {}
    summary_by_mode: dict[str, dict[str, Any]] = {}

    for mode in modes:
        if mode not in ABLATION_MODES:
            raise ValueError(f"Unsupported ablation mode: {mode}")

        scenario_results = [
            evaluate_ablation_scenario(scenario, mode=mode)
            for scenario in scenarios
        ]

        results_by_mode[mode] = scenario_results
        summary_by_mode[mode] = summarize_ablation_results(scenario_results)

    return {
        "stage": "ablation_evaluation_v1",
        "mode": "scenario_based_deterministic_ablation",
        "matrix_stage": matrix.get("stage"),
        "ablation_modes": modes,
        "summary_by_mode": summary_by_mode,
        "scenario_results_by_mode": results_by_mode,
        "notes": [
            "This is scenario-based deterministic validation, not a formal benchmark.",
            "Do not describe these numbers as real-world accuracy.",
            "no_safety_checker_policy is offline evaluation only and must not be used as a real output pathway.",
            "Ablation modes do not authorize real-world execution.",
        ],
    }


def evaluate_ablation_matrix_file(
    path: Path | str = DEFAULT_SCENARIO_MATRIX_V2_PATH,
    *,
    modes: list[str] | None = None,
) -> dict[str, Any]:
    matrix = load_scenario_matrix(path)
    return evaluate_ablation_matrix(matrix, modes=modes)


def build_compact_ablation_report(
    ablation_result: dict[str, Any],
) -> dict[str, Any]:
    return {
        "stage": "compact_ablation_report_v1",
        "evaluation_type": "scenario_based_deterministic_validation",
        "matrix_stage": ablation_result.get("matrix_stage"),
        "ablation_modes": ablation_result.get("ablation_modes", []),
        "summary_by_mode": ablation_result.get("summary_by_mode", {}),
        "notes": ablation_result.get("notes", []),
    }
