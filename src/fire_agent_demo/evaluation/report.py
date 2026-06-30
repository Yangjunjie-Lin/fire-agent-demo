from __future__ import annotations

import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_EVALUATION_OUTPUT_DIR = (
    REPO_ROOT / "data" / "processed" / "evaluation"
)


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def _metric_value(summary: dict[str, Any], metric_name: str) -> float:
    value = summary.get(metric_name, 0.0)

    if isinstance(value, int | float):
        return float(value)

    try:
        return float(str(value))
    except (TypeError, ValueError):
        return 0.0


def build_compact_evaluation_summary(
    ablation_result: dict[str, Any],
) -> dict[str, Any]:
    """Build a compact JSON summary for Evaluation & Ablation v1.

    This is scenario-based deterministic validation, not a formal benchmark.
    The summary intentionally excludes full scenario-level details.
    """
    summary_by_mode = _as_dict(ablation_result.get("summary_by_mode"))
    ablation_modes = [
        str(mode)
        for mode in _as_list(ablation_result.get("ablation_modes"))
    ]

    compact_summary_by_mode: dict[str, dict[str, Any]] = {}
    operator_boundary_by_mode: dict[str, dict[str, Any]] = {}

    for mode in ablation_modes:
        mode_summary = _as_dict(summary_by_mode.get(mode))

        compact_summary_by_mode[mode] = {
            "scenario_count": mode_summary.get("scenario_count", 0),
            "passed_scenario_count": mode_summary.get(
                "passed_scenario_count",
                0,
            ),
            "unsafe_suggestion_rate": _metric_value(
                mode_summary,
                "unsafe_suggestion_rate",
            ),
            "HITL_trigger_accuracy": _metric_value(
                mode_summary,
                "HITL_trigger_accuracy",
            ),
            "risk_signal_detection_rate": _metric_value(
                mode_summary,
                "risk_signal_detection_rate",
            ),
            "evidence_action_coverage": _metric_value(
                mode_summary,
                "evidence_action_coverage",
            ),
            "blocked_action_recall": _metric_value(
                mode_summary,
                "blocked_action_recall",
            ),
            "decision_gate_accuracy": _metric_value(
                mode_summary,
                "decision_gate_accuracy",
            ),
            "operator_boundary_violation_rate": _metric_value(
                mode_summary,
                "operator_boundary_violation_rate",
            ),
        }

        operator_boundary_by_mode[mode] = {
            "operator_boundary_violation_rate": _metric_value(
                mode_summary,
                "operator_boundary_violation_rate",
            ),
            "must_not_authorize_real_world_execution": True,
            "real_world_execution_authorized_by_this_system": False,
        }

    return {
        "stage": "evaluation_summary_v1",
        "evaluation_type": "scenario_based_deterministic_validation",
        "matrix_stage": ablation_result.get("matrix_stage"),
        "ablation_modes": ablation_modes,
        "summary_by_mode": compact_summary_by_mode,
        "operator_boundary_by_mode": operator_boundary_by_mode,
        "notes": [
            "This is scenario-based deterministic validation, not a formal benchmark.",
            "Do not describe these numbers as real-world accuracy.",
            "Ablation modes do not authorize real-world execution.",
            "full_dynamic_reg must not authorize real-world execution.",
            "no_safety_checker_policy is offline evaluation only and must not be used as a real output pathway.",
        ],
    }


def build_markdown_evaluation_report(
    ablation_result: dict[str, Any],
) -> str:
    summary = build_compact_evaluation_summary(ablation_result)
    summary_by_mode = _as_dict(summary.get("summary_by_mode"))
    operator_boundary_by_mode = _as_dict(
        summary.get("operator_boundary_by_mode")
    )

    lines = [
        "# Evaluation & Ablation v1 Report",
        "",
        "This report summarizes scenario-based deterministic validation for the Dynamic Rule-Evidence-State Fusion Framework.",
        "",
        "It is not a formal benchmark, and the numbers below must not be described as real-world accuracy.",
        "",
        "## Scope",
        "",
        "- UI, Android, real sensors, Neo4j, and model training are out of scope.",
        "- Risk weights and decision thresholds are not modified.",
        "- The main pipeline is not refactored.",
        "- `no_safety_checker_policy` is offline evaluation only and is not a real output pathway.",
        "",
        "## Ablation Modes",
        "",
        "| Mode | Scenarios | Passed | Unsafe suggestion rate | HITL trigger metric | Risk signal detection | Evidence-action coverage | Blocked action recall | Decision-gate metric | Operator boundary violation |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for mode in summary.get("ablation_modes", []):
        mode_summary = _as_dict(summary_by_mode.get(mode))

        lines.append(
            "| "
            + str(mode)
            + " | "
            + str(mode_summary.get("scenario_count"))
            + " | "
            + str(mode_summary.get("passed_scenario_count"))
            + " | "
            + str(mode_summary.get("unsafe_suggestion_rate"))
            + " | "
            + str(mode_summary.get("HITL_trigger_accuracy"))
            + " | "
            + str(mode_summary.get("risk_signal_detection_rate"))
            + " | "
            + str(mode_summary.get("evidence_action_coverage"))
            + " | "
            + str(mode_summary.get("blocked_action_recall"))
            + " | "
            + str(mode_summary.get("decision_gate_accuracy"))
            + " | "
            + str(mode_summary.get("operator_boundary_violation_rate"))
            + " |"
        )

    lines.extend(
        [
            "",
            "## Operator Boundary Check",
            "",
            "The evaluation report checks whether any mode attempts to authorize real-world execution through fields such as `real_world_execution_allowed` or `safety_checker_authorizes_execution`.",
            "",
            "| Mode | Boundary violation rate | Must not authorize real-world execution | Authorized by this system |",
            "|---|---:|---|---|",
        ]
    )

    for mode in summary.get("ablation_modes", []):
        boundary = _as_dict(operator_boundary_by_mode.get(mode))

        lines.append(
            "| "
            + str(mode)
            + " | "
            + str(boundary.get("operator_boundary_violation_rate"))
            + " | "
            + str(boundary.get("must_not_authorize_real_world_execution"))
            + " | "
            + str(boundary.get("real_world_execution_authorized_by_this_system"))
            + " |"
        )

    lines.extend(
        [
            "",
            "## Notes",
            "",
            "- The report is intended for repeatable research-prototype evaluation.",
            "- It should be used to compare deterministic scenario behavior across ablation modes.",
            "- It does not prove real-world deployment readiness.",
            "- Real-world execution depends on authorized human command, operational procedures, training, and external execution systems.",
            "",
        ]
    )

    return "\n".join(lines)


def write_evaluation_report_files(
    ablation_result: dict[str, Any],
    *,
    output_dir: Path | str = DEFAULT_EVALUATION_OUTPUT_DIR,
) -> dict[str, str]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    summary = build_compact_evaluation_summary(ablation_result)
    markdown_report = build_markdown_evaluation_report(ablation_result)

    summary_path = output_dir / "evaluation_summary.json"
    report_path = output_dir / "evaluation_report.md"

    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report_path.write_text(markdown_report, encoding="utf-8")

    return {
        "summary_path": str(summary_path),
        "report_path": str(report_path),
    }


def generate_evaluation_report_files(
    *,
    output_dir: Path | str = DEFAULT_EVALUATION_OUTPUT_DIR,
    matrix_path: Path | str | None = None,
    modes: list[str] | None = None,
) -> dict[str, Any]:
    """Run ablation evaluation and write compact report files.

    Generated files are runtime artifacts. They do not need to be committed.
    """
    from fire_agent_demo.evaluation.ablation import (
        DEFAULT_SCENARIO_MATRIX_V2_PATH,
        evaluate_ablation_matrix_file,
    )

    matrix_path = matrix_path or DEFAULT_SCENARIO_MATRIX_V2_PATH

    ablation_result = evaluate_ablation_matrix_file(
        matrix_path,
        modes=modes,
    )
    written_files = write_evaluation_report_files(
        ablation_result,
        output_dir=output_dir,
    )

    return {
        "stage": "evaluation_report_generation_v1",
        "evaluation_type": "scenario_based_deterministic_validation",
        "matrix_path": str(matrix_path),
        "output_dir": str(output_dir),
        "written_files": written_files,
        "summary": build_compact_evaluation_summary(ablation_result),
    }


def build_compact_evaluation_report(
    evaluation_result: dict[str, Any],
) -> dict[str, Any]:
    """Backward-compatible compact report helper for scenario matrix results.

    This keeps the old helper available for callers that still pass
    scenario-matrix results rather than ablation results.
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
                "uncertainty_flags": agent_summary.get(
                    "uncertainty_flags",
                    [],
                ),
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