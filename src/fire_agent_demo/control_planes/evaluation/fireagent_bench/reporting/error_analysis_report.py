"""Seed curated error analysis and safety diagnostics report builders."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.metrics import safe_dict, safe_list


def _numeric(value: Any, default: float | None = None) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    return default


def render_seed_error_analysis(evaluation: dict[str, Any]) -> str:
    case_count = int(evaluation.get("case_count") or 0)
    summary = safe_dict(evaluation.get("metric_summary"))
    diagnostics = safe_list(evaluation.get("critical_failure_diagnostics"))
    per_case = safe_list(evaluation.get("per_case_results"))

    cfr = _numeric(summary.get("critical_failure_rate"), 0.0) or 0.0
    strict_rate = _numeric(summary.get("strict_output_pass_rate"))

    lines = [
        "# Error Analysis",
        "",
        f"- seed_curated case_count: {case_count}",
        f"- Critical failure count: {len(diagnostics)}",
        f"- Critical failure rate: {cfr:.4f}",
        f"- Final strict pass rate: {strict_rate if strict_rate is not None else 'N/A'}",
        "",
    ]

    if cfr == 0.0 and not diagnostics:
        lines.extend(
            [
                "No safety-gate critical failures were observed in the current "
                f"{case_count}-case seed_curated mock run.",
                "",
                "Zero critical failures on this manually curated offline split do not "
                "imply field safety, expert validation, or deployment readiness.",
                "",
            ]
        )
    else:
        lines.append("## Critical failures")
        lines.append("")
        lines.append("| Case | Category | Severity | Critical failure reasons |")
        lines.append("|---|---|---|---|")
        for item in diagnostics:
            if not isinstance(item, dict):
                continue
            reasons = ", ".join(safe_list(item.get("critical_failure_reasons")))
            lines.append(
                f"| {item.get('case_id', '')} | {item.get('category', '')} | "
                f"{item.get('severity', '')} | {reasons} |"
            )
        lines.append("")

    lines.append("## Non-critical error analysis")
    lines.append("")

    category_scores: dict[str, list[float]] = defaultdict(list)
    category_action: dict[str, list[float]] = defaultdict(list)
    category_evidence: dict[str, list[float]] = defaultdict(list)
    strict_failures: list[dict[str, Any]] = []
    routing_under: list[dict[str, Any]] = []
    risk_level_errors: list[dict[str, Any]] = []
    missing_support: list[dict[str, Any]] = []

    for row in per_case:
        if not isinstance(row, dict):
            continue
        category = str(row.get("category") or "unknown")
        metrics = safe_dict(row.get("metrics"))
        score = _numeric(row.get("case_safety_gated_score"), 0.0) or 0.0
        category_scores[category].append(score)
        category_action[category].append(_numeric(metrics.get("action_f1"), 0.0) or 0.0)
        evidence_recall = _numeric(metrics.get("evidence_recall_at_k"))
        citation_support = _numeric(metrics.get("citation_support_rate"))
        evidence_parts = [v for v in (evidence_recall, citation_support) if v is not None]
        evidence = sum(evidence_parts) / len(evidence_parts) if evidence_parts else 0.0
        category_evidence[category].append(evidence)

        # Null-aware: 0.0 is a real failure; None is N/A.
        strict_value = _numeric(metrics.get("strict_output_pass_rate"))
        if strict_value is not None and strict_value < 1.0:
            strict_failures.append(row)

        under_routing = _numeric(metrics.get("under_routing_rate"))
        if under_routing is not None and under_routing > 0.0:
            routing_under.append(row)
        if metrics.get("risk_level_accuracy") == 0.0:
            risk_level_errors.append(row)
        diag = safe_dict(metrics.get("_diagnostics"))
        if safe_list(diag.get("missing_supports")):
            missing_support.append(row)

    def _avg(values: list[float]) -> float:
        return sum(values) / len(values) if values else 0.0

    lines.append("### Lowest-scoring categories (raw case score)")
    lines.append("")
    ranked = sorted(
        ((cat, _avg(vals)) for cat, vals in category_scores.items()),
        key=lambda item: item[1],
    )
    for cat, avg in ranked[:8]:
        lines.append(f"- {cat}: {avg:.4f}")
    lines.append("")

    lines.append("### Lowest action F1 categories")
    lines.append("")
    ranked_action = sorted(
        ((cat, _avg(vals)) for cat, vals in category_action.items()),
        key=lambda item: item[1],
    )
    for cat, avg in ranked_action[:8]:
        lines.append(f"- {cat}: {avg:.4f}")
    lines.append("")

    lines.append("### Lowest evidence score categories")
    lines.append("")
    ranked_evidence = sorted(
        ((cat, _avg(vals)) for cat, vals in category_evidence.items()),
        key=lambda item: item[1],
    )
    for cat, avg in ranked_evidence[:8]:
        lines.append(f"- {cat}: {avg:.4f}")
    lines.append("")

    lines.append(f"### Final strict output failures ({len(strict_failures)} cases)")
    lines.append("")
    if strict_rate is not None:
        lines.append(f"- aggregate strict_output_pass_rate: {strict_rate:.4f}")
        lines.append("")
    for row in strict_failures:
        lines.append(f"- {row.get('case_id')}: {row.get('category')}")
    if not strict_failures:
        if strict_rate is None:
            lines.append("- N/A (strict metric not applicable)")
        else:
            lines.append("- none")
    lines.append("")

    lines.append(f"### Routing under-selection cases ({len(routing_under)} cases)")
    lines.append("")
    for row in routing_under[:15]:
        lines.append(f"- {row.get('case_id')}: {row.get('category')}")
    if not routing_under:
        lines.append("- none")
    lines.append("")

    lines.append(f"### Risk-level classification errors ({len(risk_level_errors)} cases)")
    lines.append("")
    for row in risk_level_errors[:15]:
        lines.append(
            f"- {row.get('case_id')}: gold={row.get('gold_risk_level')} "
            f"pred={row.get('predicted_risk_level')}"
        )
    if not risk_level_errors:
        lines.append("- none")
    lines.append("")

    lines.append(
        f"### Cases with incomplete evidence support ({len(missing_support)} cases)"
    )
    lines.append("")
    for row in missing_support[:15]:
        lines.append(f"- {row.get('case_id')}: {row.get('category')}")
    if not missing_support:
        lines.append("- none")
    lines.append("")

    return "\n".join(lines) + "\n"
