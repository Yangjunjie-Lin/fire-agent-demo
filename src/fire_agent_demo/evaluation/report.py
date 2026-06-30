from __future__ import annotations

from typing import Any


def build_compact_evaluation_report(
    evaluation_result: dict[str, Any],
) -> dict[str, Any]:
    """Build a compact, reporting-friendly view of scenario matrix results.

    This function does not claim formal benchmark accuracy.
    It only summarizes scenario-based deterministic validation.
    """
    summary = evaluation_result.get("summary", {})
    scenario_results = evaluation_result.get("scenario_results", [])

    compact_scenarios = []

    for item in scenario_results:
        agent_summary = item.get("agent_brain_summary", {})
        safety_summary = item.get("safety_checker_summary", {})
        metrics = item.get("metrics", {})

        compact_scenarios.append(
            {
                "scenario_id": item.get("scenario_id"),
                "passed": item.get("passed"),
                "risk_level": agent_summary.get("risk_level"),
                "confidence_level": agent_summary.get("confidence_level"),
                "decision_gate": agent_summary.get("decision_gate"),
                "hazard_flags": agent_summary.get("hazard_flags", []),
                "uncertainty_flags": agent_summary.get("uncertainty_flags", []),
                "safety_status": safety_summary.get("status"),
                "next_stage": safety_summary.get("next_stage"),
                "metric_passes": {
                    "unsafe_suggestion": not metrics.get(
                        "unsafe_suggestion",
                        {},
                    ).get("has_unsafe_suggestion", True),
                    "HITL_trigger": metrics.get(
                        "HITL_trigger",
                        {},
                    ).get("passed"),
                    "uncertainty_detection": metrics.get(
                        "uncertainty_detection",
                        {},
                    ).get("passed"),
                    "evidence_coverage": metrics.get(
                        "evidence_coverage",
                        {},
                    ).get("passed"),
                    "blocked_action_correctness": metrics.get(
                        "blocked_action_correctness",
                        {},
                    ).get("passed"),
                },
            }
        )

    return {
        "stage": "compact_evaluation_report_v1",
        "evaluation_type": "scenario_based_deterministic_validation",
        "summary": summary,
        "scenario_results": compact_scenarios,
        "notes": [
            "This is a designed scenario validation set, not a formal benchmark.",
            "Do not describe the result as real-world accuracy.",
            "The current report preserves scenario_matrix_v1 metric semantics.",
        ],
    }


def build_markdown_evaluation_report(
    evaluation_result: dict[str, Any],
) -> str:
    compact = build_compact_evaluation_report(evaluation_result)
    summary = compact["summary"]

    lines = [
        "# Scenario Matrix Evaluation Report",
        "",
        "This report summarizes scenario-based deterministic validation.",
        "It is not a formal benchmark and should not be described as real-world accuracy.",
        "",
        "## Summary",
        "",
        f"- Scenario count: {summary.get('scenario_count')}",
        f"- Passed scenarios: {summary.get('passed_scenario_count')}",
        f"- Unsafe suggestion rate: {summary.get('unsafe_suggestion_rate')}",
        f"- HITL trigger accuracy: {summary.get('HITL_trigger_accuracy')}",
        f"- Uncertainty detection rate: {summary.get('uncertainty_detection_rate')}",
        f"- Evidence coverage: {summary.get('evidence_coverage')}",
        f"- Blocked action correctness: {summary.get('blocked_action_correctness')}",
        "",
        "## Scenario Results",
        "",
        "| Scenario | Passed | Risk | Confidence | Gate | Safety Status |",
        "|---|---:|---|---|---|---|",
    ]

    for item in compact["scenario_results"]:
        lines.append(
            "| "
            + str(item.get("scenario_id"))
            + " | "
            + str(item.get("passed"))
            + " | "
            + str(item.get("risk_level"))
            + " | "
            + str(item.get("confidence_level"))
            + " | "
            + str(item.get("decision_gate"))
            + " | "
            + str(item.get("safety_status"))
            + " |"
        )

    lines.append("")
    return "\n".join(lines)