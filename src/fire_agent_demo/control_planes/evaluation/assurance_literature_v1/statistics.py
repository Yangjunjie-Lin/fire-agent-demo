from __future__ import annotations

import math
import statistics
from typing import Any, Mapping, Sequence

from fire_agent_demo.control_planes.evaluation.module_baseline_v1.statistics import summarize
from fire_agent_demo.control_planes.evaluation.assurance_literature_v1.scoring import CAPABILITY_WEIGHTS
from scripts.evaluation.research.statistics import (
    exact_mcnemar,
    holm_adjust,
    paired_case_bootstrap,
    wilcoxon_signed_rank,
)


def descriptive(values: Sequence[float], *, total_count: int, failures: int = 0, timeouts: int = 0) -> dict[str, Any]:
    result = summarize([float(value) for value in values], total_count=total_count)
    result.update({"failure_count": failures, "timeout_count": timeouts})
    return result


def paired_continuous(
    baseline: Mapping[str, float],
    treatment: Mapping[str, float],
    *,
    practical_threshold: float = 0.02,
    bootstrap_resamples: int = 10000,
    seed: int = 202607,
) -> dict[str, Any]:
    common = sorted(set(baseline) & set(treatment))
    if not common:
        return {
            "paired_n": 0,
            "status": "INSUFFICIENT_EVIDENCE",
            "p_value": None,
            "adjusted_p": None,
            "effect_size": None,
            "bootstrap_95_ci": [None, None],
            "significant": False,
        }
    differences = [float(treatment[key]) - float(baseline[key]) for key in common]
    wilcoxon = wilcoxon_signed_rank(differences)
    bootstrap = paired_case_bootstrap(
        baseline,
        treatment,
        iterations=bootstrap_resamples,
        seed=seed,
    )
    low, high = bootstrap["ci_low"], bootstrap["ci_high"]
    practical = abs(float(bootstrap["point_estimate"])) >= practical_threshold
    excludes_zero = bool(low is not None and high is not None and (float(low) > 0 or float(high) < 0))
    significant = bool(float(wilcoxon["p_value"]) < 0.05 and practical and excludes_zero)
    return {
        "paired_n": len(common),
        "case_ids": common,
        "mean_delta": statistics.fmean(differences),
        "p_value": wilcoxon["p_value"],
        "adjusted_p": None,
        "effect_size": wilcoxon.get("effect_size"),
        "effect_size_name": "rank_biserial",
        "bootstrap_95_ci": [low, high],
        "practical_threshold_reached": practical,
        "ci_excludes_no_effect": excludes_zero,
        "significant": significant,
        "status": "SIGNIFICANTLY_OUTPERFORMS" if significant else "NOT_STATISTICALLY_SIGNIFICANT",
    }


def apply_holm(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    indexes = [index for index, row in enumerate(rows) if row.get("p_value") is not None]
    adjusted = holm_adjust([float(rows[index]["p_value"]) for index in indexes]) if indexes else []
    for index, value in zip(indexes, adjusted):
        rows[index]["adjusted_p"] = value
        rows[index]["significant"] = bool(
            value < 0.05
            and rows[index].get("practical_threshold_reached")
            and rows[index].get("ci_excludes_no_effect")
        )
        rows[index]["status"] = (
            "SIGNIFICANTLY_OUTPERFORMS" if rows[index]["significant"] else "NOT_STATISTICALLY_SIGNIFICANT"
        )
    return rows


__all__ = ["apply_holm", "descriptive", "exact_mcnemar", "paired_continuous"]

