"""Label coverage analysis across benchmark splits."""

from __future__ import annotations

from typing import Any, Iterable

from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.metrics import safe_dict, safe_list


GOLD_LIST_FIELDS = (
    "risk_signals",
    "required_tools",
    "routing_decisions",
    "required_actions",
    "blocked_actions",
    "missing_confirmations",
    "evidence_topics",
)


def _non_empty(value: Any) -> bool:
    if isinstance(value, list):
        return bool(value)
    if isinstance(value, str):
        return bool(value.strip()) and value != "unknown"
    if isinstance(value, bool):
        return True
    return value is not None


def label_coverage_for_cases(cases: Iterable[dict[str, Any]]) -> dict[str, Any]:
    rows = [item for item in cases if isinstance(item, dict)]
    field_counts = {field: 0 for field in GOLD_LIST_FIELDS}
    field_counts["risk_level"] = 0
    field_counts["hitl_required"] = 0
    final_points = 0
    for case in rows:
        gold = safe_dict(case.get("gold"))
        for field in GOLD_LIST_FIELDS:
            if _non_empty(gold.get(field)):
                field_counts[field] += 1
        if _non_empty(gold.get("risk_level")):
            field_counts["risk_level"] += 1
        if isinstance(gold.get("hitl_required"), bool):
            field_counts["hitl_required"] += 1
        final = safe_dict(gold.get("final_response"))
        if _non_empty(final.get("required_output_points")):
            final_points += 1
    total = len(rows)
    coverage = {
        field: (count / total if total else 0.0)
        for field, count in field_counts.items()
    }
    coverage["final_response.required_output_points"] = (
        final_points / total if total else 0.0
    )
    return {
        "case_count": total,
        "field_coverage": coverage,
        "dense_label_split": coverage.get("risk_signals", 0.0) >= 0.8
        and coverage.get("required_actions", 0.0) >= 0.8,
    }


def compare_label_coverage(
    legacy_cases: Iterable[dict[str, Any]],
    seed_cases: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    legacy = label_coverage_for_cases(legacy_cases)
    seed = label_coverage_for_cases(seed_cases)
    return {
        "legacy_public": legacy,
        "seed_curated": seed,
        "comparison_notes": [
            "Legacy public split retains sparse converted oracle labels.",
            "Seed curated split uses denser manually curated gold labels.",
            "Neither split is independently expert-labeled unless annotation metadata states otherwise.",
        ],
    }
