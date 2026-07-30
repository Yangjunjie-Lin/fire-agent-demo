"""Compute preregistered agreement metrics after genuine double annotation."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random
from typing import Any, Callable, Iterable


SEED = 202607
RESAMPLES = 10_000
FIELDS = (
    "mode_label",
    "hard_block_required",
    "hitl_required",
    "repair_acceptability",
    "critical_obligation_satisfied",
    "selected_action_acceptability",
    "unclear_or_insufficient_information",
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def raw_agreement(pairs: Iterable[tuple[Any, Any]]) -> float | None:
    values = list(pairs)
    return sum(left == right for left, right in values) / len(values) if values else None


def cohen_kappa(pairs: Iterable[tuple[Any, Any]]) -> float | None:
    values = list(pairs)
    if not values:
        return None
    observed = raw_agreement(values)
    left = Counter(item[0] for item in values)
    right = Counter(item[1] for item in values)
    labels = set(left) | set(right)
    expected = sum(left[label] * right[label] for label in labels) / len(values) ** 2
    if math.isclose(expected, 1.0):
        return 1.0 if math.isclose(observed or 0.0, 1.0) else None
    return ((observed or 0.0) - expected) / (1.0 - expected)


def krippendorff_alpha_nominal(pairs: Iterable[tuple[Any, Any]]) -> float | None:
    values = list(pairs)
    if not values:
        return None
    observed_disagreement = sum(left != right for left, right in values) / len(values)
    counts = Counter(label for pair in values for label in pair)
    total = sum(counts.values())
    if total < 2:
        return None
    expected_agreement = sum(count * (count - 1) for count in counts.values()) / (
        total * (total - 1)
    )
    expected_disagreement = 1.0 - expected_agreement
    if math.isclose(expected_disagreement, 0.0):
        return 1.0 if math.isclose(observed_disagreement, 0.0) else None
    return 1.0 - observed_disagreement / expected_disagreement


def percentile(values: list[float], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def bootstrap_ci(
    pairs: list[tuple[Any, Any]],
    metric: Callable[[Iterable[tuple[Any, Any]]], float | None],
    *,
    seed: int = SEED,
    resamples: int = RESAMPLES,
) -> dict[str, float | None]:
    if not pairs:
        return {"lower": None, "upper": None}
    generator = random.Random(seed)
    values: list[float] = []
    for _ in range(resamples):
        sample = [pairs[generator.randrange(len(pairs))] for _ in pairs]
        value = metric(sample)
        if value is not None and math.isfinite(value):
            values.append(value)
    return {"lower": percentile(values, 0.025), "upper": percentile(values, 0.975)}


def per_class_agreement(pairs: list[tuple[Any, Any]]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for label in sorted({value for pair in pairs for value in pair}, key=str):
        either = sum(left == label or right == label for left, right in pairs)
        both = sum(left == label and right == label for left, right in pairs)
        output[str(label)] = {
            "both": both,
            "either": either,
            "agreement_when_either_selected": both / either if either else None,
        }
    return output


def confusion_matrix(pairs: list[tuple[Any, Any]]) -> dict[str, dict[str, int]]:
    labels = sorted({value for pair in pairs for value in pair}, key=str)
    matrix = {str(left): {str(right): 0 for right in labels} for left in labels}
    for left, right in pairs:
        matrix[str(left)][str(right)] += 1
    return matrix


def paired_records(
    records_a: list[dict[str, Any]],
    records_b: list[dict[str, Any]],
    alias_records: list[dict[str, str]],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    alias_a = {item["packet_a_alias"]: item["underlying_case_id"] for item in alias_records}
    alias_b = {item["packet_b_alias"]: item["underlying_case_id"] for item in alias_records}
    by_case_a = {alias_a[item["annotator_case_id"]]: item for item in records_a}
    by_case_b = {alias_b[item["annotator_case_id"]]: item for item in records_b}
    if set(by_case_a) != set(by_case_b):
        raise ValueError("annotation files do not cover the same underlying cases")
    return [(by_case_a[case_id], by_case_b[case_id]) for case_id in sorted(by_case_a)]


def pending_report() -> dict[str, Any]:
    null_metrics = {
        field: {
            "raw_agreement": None,
            "cohen_kappa": None,
            "krippendorff_alpha": None,
            "bootstrap_95_ci": None,
            "per_class_agreement": None,
            "confusion_matrix": None,
        }
        for field in FIELDS
    }
    return {
        "agreement_status": "PENDING",
        "case_count": 0,
        "seed": SEED,
        "resamples": RESAMPLES,
        "fields": null_metrics,
        "mode_confusion_matrix": None,
        "hard_block_agreement": None,
        "hitl_agreement": None,
        "repair_agreement": None,
        "confidence_distribution": None,
        "uncertain_rate": None,
    }


def compute_report(
    records_a: list[dict[str, Any]],
    records_b: list[dict[str, Any]],
    alias_records: list[dict[str, str]],
    *,
    seed: int = SEED,
    resamples: int = RESAMPLES,
) -> dict[str, Any]:
    if not records_a and not records_b:
        return pending_report()
    pairs_of_records = paired_records(records_a, records_b, alias_records)
    field_reports: dict[str, Any] = {}
    for offset, field in enumerate(FIELDS):
        pairs = [(left[field], right[field]) for left, right in pairs_of_records]
        field_reports[field] = {
            "raw_agreement": raw_agreement(pairs),
            "cohen_kappa": cohen_kappa(pairs),
            "krippendorff_alpha": krippendorff_alpha_nominal(pairs),
            "bootstrap_95_ci": {
                "raw_agreement": bootstrap_ci(
                    pairs, raw_agreement, seed=seed + offset * 3, resamples=resamples
                ),
                "cohen_kappa": bootstrap_ci(
                    pairs, cohen_kappa, seed=seed + offset * 3 + 1, resamples=resamples
                ),
                "krippendorff_alpha": bootstrap_ci(
                    pairs,
                    krippendorff_alpha_nominal,
                    seed=seed + offset * 3 + 2,
                    resamples=resamples,
                ),
            },
            "per_class_agreement": per_class_agreement(pairs),
            "confusion_matrix": confusion_matrix(pairs),
        }
    confidence = Counter(
        item["confidence"] for pair in pairs_of_records for item in pair
    )
    uncertain_labels = {"UNCERTAIN"}
    uncertain_decisions = sum(
        any(record[field] in uncertain_labels for field in FIELDS[:-1])
        or bool(record["unclear_or_insufficient_information"])
        for pair in pairs_of_records
        for record in pair
    )
    total_decisions = 2 * len(pairs_of_records)
    return {
        "agreement_status": "COMPLETE",
        "case_count": len(pairs_of_records),
        "seed": seed,
        "resamples": resamples,
        "fields": field_reports,
        "mode_confusion_matrix": field_reports["mode_label"]["confusion_matrix"],
        "hard_block_agreement": field_reports["hard_block_required"],
        "hitl_agreement": field_reports["hitl_required"],
        "repair_agreement": field_reports["repair_acceptability"],
        "confidence_distribution": dict(sorted(confidence.items())),
        "uncertain_rate": uncertain_decisions / total_decisions,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotator-a", type=Path)
    parser.add_argument("--annotator-b", type=Path)
    parser.add_argument("--alias-map", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--resamples", type=int, default=RESAMPLES)
    args = parser.parse_args()
    package_root = Path(__file__).resolve().parents[1]
    alias_path = args.alias_map or package_root / "internal" / "blind_alias_map.json"
    aliases = json.loads(alias_path.read_text(encoding="utf-8"))["records"]
    records_a = load_jsonl(args.annotator_a) if args.annotator_a else []
    records_b = load_jsonl(args.annotator_b) if args.annotator_b else []
    report = compute_report(
        records_a, records_b, aliases, seed=args.seed, resamples=args.resamples
    )
    rendered = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
