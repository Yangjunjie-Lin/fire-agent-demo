"""Paired bootstrap, effect size and corrected comparison output."""

from __future__ import annotations

import math
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.statistics.bootstrap import bootstrap_ci, holm_correction, paired_bootstrap_test


def _effect_size(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or not left:
        return None
    differences = [a - b for a, b in zip(left, right)]
    mean = sum(differences) / len(differences)
    if len(differences) < 2:
        return 0.0
    variance = sum((item - mean) ** 2 for item in differences) / (len(differences) - 1)
    deviation = math.sqrt(variance)
    return 0.0 if deviation == 0 else mean / deviation


def compare_paired(
    method_values: dict[str, list[float | None]], *, full_method: str = "full_escp",
    bootstrap_samples: int = 2000, seed: int = 20260716,
    protocol: str = "development", minimum_paired_count: int | None = None,
) -> dict[str, Any]:
    if full_method not in method_values:
        raise ValueError("full method is required")
    comparisons, p_values = {}, {}
    threshold = minimum_paired_count if minimum_paired_count is not None else (100 if protocol == "formal" else 30)
    for method, raw in method_values.items():
        paired = [(a, b) for a, b in zip(raw, method_values[full_method]) if a is not None and b is not None]
        left, full = [float(item[0]) for item in paired], [float(item[1]) for item in paired]
        if len(paired) < threshold:
            comparisons[method] = {
                "sample_count": len(raw), "eligible_count": len(paired),
                "skipped_not_applicable": len(raw) - len(paired), "failure_count": len(raw) - len(left),
                "point_estimate": None, "confidence_interval_95": None,
                "delta_versus_full": None, "p_value": None, "corrected_p_value": None,
                "effect_size": None, "applicable_sample_count": len(paired),
                "statistical_status": "insufficient_sample", "minimum_paired_count": threshold,
            }
            continue
        ci = bootstrap_ci(left, samples=bootstrap_samples, seed=seed)
        test = paired_bootstrap_test(left, full, samples=bootstrap_samples, seed=seed)
        p_value = test.get("p_value_approx") if test.get("comparison_available") else None
        deterministic_equal = all(a == b for a, b in paired)
        comparisons[method] = {"sample_count": len(raw), "eligible_count": len(paired), "skipped_not_applicable": len(raw) - len(paired), "point_estimate": ci["mean"], "confidence_interval_95": [ci["ci_low"], ci["ci_high"]], "delta_versus_full": sum(a - b for a, b in paired) / len(paired), "p_value": None if deterministic_equal else p_value, "effect_size": _effect_size(left, full), "applicable_sample_count": len(paired), "failure_count": len(raw) - len(left), "statistical_status": "deterministic_equal_no_significance_claim" if deterministic_equal else "eligible", "minimum_paired_count": threshold}
        if p_value is not None and not deterministic_equal:
            p_values[method] = float(p_value)
    corrected = holm_correction(p_values)
    for method, value in corrected.items():
        comparisons[method]["corrected_p_value"] = value
    return {"schema_version": "escp-statistics-v2", "experiment_name": "statistics_pipeline_smoke" if protocol != "formal" else "formal_statistics", "protocol": protocol, "full_method": full_method, "comparisons": comparisons, "multiple_comparison_correction": "holm", "minimum_paired_count": threshold, "seed": seed}
