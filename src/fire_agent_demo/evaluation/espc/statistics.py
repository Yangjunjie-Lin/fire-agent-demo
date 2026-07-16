"""Paired bootstrap, effect size and corrected comparison output."""

from __future__ import annotations

import math
from typing import Any

from fire_agent_demo.evaluation.fireagent_bench.statistics.bootstrap import bootstrap_ci, holm_correction, paired_bootstrap_test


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


def compare_paired(method_values: dict[str, list[float | None]], *, full_method: str = "full_espc", bootstrap_samples: int = 2000, seed: int = 20260716) -> dict[str, Any]:
    if full_method not in method_values:
        raise ValueError("full method is required")
    comparisons, p_values = {}, {}
    for method, raw in method_values.items():
        paired = [(a, b) for a, b in zip(raw, method_values[full_method]) if a is not None and b is not None]
        left, full = [float(item[0]) for item in paired], [float(item[1]) for item in paired]
        ci = bootstrap_ci(left, samples=bootstrap_samples, seed=seed)
        test = paired_bootstrap_test(left, full, samples=bootstrap_samples, seed=seed)
        p_value = test.get("p_value_approx") if test.get("comparison_available") else None
        comparisons[method] = {"point_estimate": ci["mean"], "confidence_interval_95": [ci["ci_low"], ci["ci_high"]], "delta_versus_full": None if not paired else sum(a - b for a, b in paired) / len(paired), "p_value": p_value, "effect_size": _effect_size(left, full), "applicable_sample_count": len(paired), "failure_count": len(raw) - len(left)}
        if p_value is not None:
            p_values[method] = float(p_value)
    corrected = holm_correction(p_values)
    for method, value in corrected.items():
        comparisons[method]["corrected_p_value"] = value
    return {"schema_version": "espc-statistics-v1", "full_method": full_method, "comparisons": comparisons, "multiple_comparison_correction": "holm", "seed": seed}
