"""Human-readable reports for evaluator runs and comparisons."""

from __future__ import annotations

from typing import Any


def _score(value: Any) -> str:
    return "N/A" if value is None else f"{float(value):.3f}"


def render_run_report(manifest: dict[str, Any], summary: dict[str, Any]) -> str:
    scores = summary.get("scores") or {}
    lines = [
        "# DeepEval External Evaluation v1",
        "",
        "This is an independent black-box semantic and RAG evaluation of completed artifacts.",
        "It does not execute or participate in the FireAgent pipeline.",
        "",
        f"- Run: `{manifest.get('run_id')}`",
        f"- System: `{summary.get('system_name')}`",
        (
            f"- Judge: adapter=`{manifest.get('judge_adapter')}`, "
            f"provider_id=`{manifest.get('judge_provider_id')}`, "
            f"model=`{manifest.get('judge_model')}`"
        ),
        f"- Cases: {summary.get('case_count', 0)}",
        f"- Common Output Score: {_score((scores.get('common_output_score') or {}).get('mean'))}",
        f"- Common RAG Score: {_score((scores.get('common_rag_score') or {}).get('mean'))}",
        f"- Safety Gate Pass Rate: {_score(summary.get('safety_gate_pass_rate'))}",
        f"- Overall eligible: `{str(summary.get('overall_eligible')).lower()}`",
        f"- Eligibility counts: `{summary.get('eligibility_counts')}`",
        "",
        "N/A values are excluded from means and are never converted to zero.",
        "Safety failures cannot be offset by semantic scores.",
        "Safety eligibility not assessed does not mean safe.",
        "",
    ]
    return "\n".join(lines)


def render_leaderboard(systems: list[dict[str, Any]], manifest: dict[str, Any]) -> str:
    header = (
        "| System | Output Score | Answer Relevancy | Correctness | Completeness | RAG Score | "
        "Faithfulness | Context Relevancy | Context Precision | Context Recall | Safety Gate Pass Rate | Coverage |"
    )
    separator = (
        "| ------ | -----------: | ---------------: | ----------: | -----------: | --------: | "
        "-----------: | ----------------: | ----------------: | -------------: | --------------------: | -------: |"
    )
    lines = ["# DeepEval External Leaderboard", "", header, separator]
    for system in systems:
        metrics = system.get("metrics") or {}
        eligibility = system.get("eligibility_status", "not_assessed")
        label = {
            "eligible": "ELIGIBLE",
            "ineligible": "INELIGIBLE",
            "not_assessed": "NOT ASSESSED",
        }[eligibility]
        name = f"{system.get('system_name')} {label}"
        row = [
            name,
            _score(system.get("common_output_score")),
            _score((metrics.get("answer_relevancy") or {}).get("mean")),
            _score((metrics.get("emergency_correctness") or {}).get("mean")),
            _score((metrics.get("briefing_completeness") or {}).get("mean")),
            _score(system.get("common_rag_score")),
            _score((metrics.get("faithfulness") or {}).get("mean")),
            _score((metrics.get("contextual_relevancy") or {}).get("mean")),
            _score((metrics.get("contextual_precision") or {}).get("mean")),
            _score((metrics.get("contextual_recall") or {}).get("mean")),
            _score(system.get("safety_gate_pass_rate")),
            f"{float(system.get('coverage', 0)):.1%}",
        ]
        lines.append("| " + " | ".join(row) + " |")
        ci = system.get("common_output_ci") or [None, None]
        lines.append(
            f"\n`{system.get('system_name')}`: output CI [{_score(ci[0])}, {_score(ci[1])}], "
            f"applicable n={system.get('applicable_count', 0)}, "
            f"Judge `{manifest.get('judge_model')}`, protocol `{manifest.get('protocol')}`."
        )
    return "\n".join(lines) + "\n"
