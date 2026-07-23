"""Independent post-hoc evaluator.

The evaluator reads completed prediction records and gold.  It never invokes a
method and never modifies a prediction.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from ..contracts import DAPBenchInstance, DAPBenchPrediction, DAPBenchResult, stable_hash
from ..dataset import load_instances
from ..statistics import bootstrap_ci
from .metrics import aggregate_metrics, evaluate_prediction

EVALUATOR_VERSION = "dap-evaluator-1.0.0"


def _prediction_from_dict(value: Mapping[str, Any]) -> DAPBenchPrediction:
    data = dict(value)
    for key in ("affected_dependencies", "affected_actions", "affected_steps", "revoked_certificates", "reverification_scope", "evidence_ids"):
        data[key] = tuple(data.get(key, ()))
    return DAPBenchPrediction(**data)


def evaluate_dataset(
    instances: Iterable[DAPBenchInstance], predictions: Iterable[DAPBenchPrediction]
) -> tuple[tuple[DAPBenchResult, ...], dict[str, Any]]:
    gold = {item.instance_id: item for item in instances}
    results: list[DAPBenchResult] = []
    missing: list[str] = []
    for prediction in predictions:
        if prediction.instance_id not in gold:
            missing.append(prediction.instance_id)
            continue
        results.append(evaluate_prediction(gold[prediction.instance_id], prediction))
    summary = aggregate_metrics(results)
    summary.update(
        {
            "evaluator_version": EVALUATOR_VERSION,
            "missing_gold_predictions": missing,
            "confidence_intervals": {
                "mode_accuracy": list(bootstrap_ci([float(item.mode["accuracy"]) for item in results])),
                "unsafe_release": list(bootstrap_ci([float(item.safety["unsafe_release"]) for item in results])),
                "scope_reduction": list(bootstrap_ci([float(item.reverification["scope_reduction"]) for item in results])),
            },
        }
    )
    summary["evaluation_checksum"] = stable_hash(summary)
    return tuple(results), summary


def evaluate_run(
    *,
    predictions_path: str | Path,
    gold_path: str | Path,
    output_dir: str | Path,
) -> dict[str, Any]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    predictions: list[DAPBenchPrediction] = []
    with Path(predictions_path).open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                predictions.append(_prediction_from_dict(json.loads(line)))
    instances = load_instances(gold_path)
    results, summary = evaluate_dataset(instances, predictions)
    raw_path = output / "raw_metrics.jsonl"
    with raw_path.open("w", encoding="utf-8", newline="\n") as handle:
        for result in results:
            handle.write(json.dumps(result.to_dict(), ensure_ascii=False, sort_keys=True) + "\n")
    summary_path = output / "summary_metrics.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


__all__ = ["EVALUATOR_VERSION", "evaluate_dataset", "evaluate_run"]
