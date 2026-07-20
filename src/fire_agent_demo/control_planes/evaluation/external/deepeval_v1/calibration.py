"""Compare external Judge scores with independent human labels."""

from __future__ import annotations

import math
import statistics
from pathlib import Path
from typing import Any

from .io import read_jsonl, write_json


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 2 or statistics.pstdev(xs) == 0 or statistics.pstdev(ys) == 0:
        return None
    mean_x, mean_y = statistics.fmean(xs), statistics.fmean(ys)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    denominator = math.sqrt(
        sum((x - mean_x) ** 2 for x in xs) * sum((y - mean_y) ** 2 for y in ys)
    )
    return numerator / denominator if denominator else None


def calibrate(
    result_path: str | Path, human_labels_path: str | Path, output_path: str | Path
) -> dict[str, Any]:
    results = read_jsonl(result_path)
    human = read_jsonl(human_labels_path)
    judge_scores = {
        (str(row["case_id"]), str(metric["metric_id"])): float(metric["score"])
        for row in results
        for metric in row.get("metrics", [])
        if metric.get("status") == "completed" and metric.get("score") is not None
    }
    pairs: list[tuple[float, float]] = []
    for label in human:
        key = (str(label.get("case_id")), str(label.get("metric_id")))
        if key in judge_scores:
            pairs.append((judge_scores[key], float(label["human_score"])))
    xs = [pair[0] for pair in pairs]
    ys = [pair[1] for pair in pairs]
    report = {
        "pair_count": len(pairs),
        "mean_absolute_error": statistics.fmean(abs(x - y) for x, y in pairs) if pairs else None,
        "pearson_correlation": _pearson(xs, ys),
        "within_0_1_rate": sum(abs(x - y) <= 0.1 for x, y in pairs) / len(pairs) if pairs else None,
        "human_expert_calibration_required_for_claims": True,
    }
    write_json(output_path, report)
    return report
