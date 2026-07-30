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


def _ranks(values: list[float]) -> list[float]:
    ordered = sorted((value, index) for index, value in enumerate(values))
    result = [0.0] * len(values)
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and ordered[end][0] == ordered[start][0]:
            end += 1
        rank = (start + 1 + end) / 2
        for _, index in ordered[start:end]:
            result[index] = rank
        start = end
    return result


def _ece(xs: list[float], ys: list[float], bins: int = 10) -> float | None:
    if not xs:
        return None
    total = 0.0
    for index in range(bins):
        low, high = index / bins, (index + 1) / bins
        members = [
            (x, y) for x, y in zip(xs, ys)
            if low <= x < high or (index == bins - 1 and x == 1.0)
        ]
        if members:
            total += len(members) / len(xs) * abs(
                statistics.fmean(item[0] for item in members)
                - statistics.fmean(item[1] for item in members)
            )
    return total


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
    pair_count = len(pairs)
    status = "available" if pair_count >= 20 else "insufficient_pairs" if pair_count else "not_available"
    reason = None if pair_count else "independent_human_labels_not_provided"
    mae = statistics.fmean(abs(x - y) for x, y in pairs) if pairs else None
    rmse = math.sqrt(statistics.fmean((x - y) ** 2 for x, y in pairs)) if pairs else None
    pearson = _pearson(xs, ys)
    spearman = _pearson(_ranks(xs), _ranks(ys)) if pairs else None
    within = sum(abs(x - y) <= 0.1 for x, y in pairs) / pair_count if pairs else None
    report = {
        "calibration_status": status,
        "reason": reason,
        "calibration_pair_count": pair_count,
        "calibration_mae": mae,
        "calibration_rmse": rmse,
        "calibration_pearson": pearson,
        "calibration_spearman": spearman,
        "calibration_within_0_1_rate": within,
        "calibration_ece": _ece(xs, ys),
        # Deprecated aliases retained for report consumers during v1 migration.
        "pair_count": pair_count,
        "mean_absolute_error": mae,
        "pearson_correlation": pearson,
        "within_0_1_rate": within,
        "human_expert_calibration_required_for_claims": True,
    }
    write_json(output_path, report)
    return report
