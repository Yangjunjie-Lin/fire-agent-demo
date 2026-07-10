#!/usr/bin/env python3
"""Evaluate a training checkpoint with the canonical FireAgent-Bench evaluator.

This is a dry-run-friendly stub: it requires a checkpoint path, optionally loads
cases/predictions, and reuses ``evaluate_benchmark`` from the existing package.
It does not download models or run GPU training.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.evaluation.fireagent_bench.core.io import read_json, read_jsonl, write_json
from fire_agent_demo.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark


def _predictions(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict) and isinstance(payload.get("predictions"), list):
        return [item for item in payload["predictions"] if isinstance(item, dict)]
    if isinstance(payload, dict) and "case_id" in payload:
        return [payload]
    raise ValueError("predictions file must be a list, a predictions wrapper, or one object")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate a checkpoint via FireAgent-Bench evaluate_benchmark."
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        required=True,
        help="Path to the training checkpoint directory or adapter weights.",
    )
    parser.add_argument("--cases", type=Path, default=None)
    parser.add_argument("--predictions", type=Path, default=None)
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Evaluation JSON output path (default under outputs/training/).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate inputs and print the evaluation plan without scoring.",
    )
    parser.add_argument(
        "--run-name",
        type=str,
        default="checkpoint_eval",
        help="Used when deriving the default output directory.",
    )
    args = parser.parse_args(argv)

    checkpoint = args.checkpoint
    if not checkpoint.exists():
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": f"checkpoint path does not exist: {checkpoint}",
                },
                indent=2,
            )
        )
        return 2

    output = args.output
    if output is None:
        output = (
            REPO_ROOT
            / "outputs"
            / "training"
            / args.run_name
            / "evaluation"
            / "checkpoint_eval.json"
        )

    plan = {
        "ok": True,
        "checkpoint": str(checkpoint),
        "cases": str(args.cases) if args.cases else None,
        "predictions": str(args.predictions) if args.predictions else None,
        "output": str(output),
        "evaluator": "fire_agent_demo.evaluation.fireagent_bench.scoring.evaluator.evaluate_benchmark",
        "dry_run": bool(args.dry_run),
        "notes": (
            "Stub entrypoint: provide exported canonical predictions for the checkpoint. "
            "Live checkpoint→scenario execution wiring is deferred; scoring always uses "
            "the shared FireAgent-Bench evaluator."
        ),
    }

    if args.dry_run:
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        return 0

    if args.cases is None or args.predictions is None:
        plan["ok"] = False
        plan["error"] = (
            "non-dry-run evaluation requires --cases and --predictions "
            "(canonical FireAgent-Bench JSONL / prediction export)"
        )
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        return 3

    cases = read_jsonl(args.cases)
    if args.predictions.suffix.lower() == ".jsonl":
        predictions = read_jsonl(args.predictions)
    else:
        predictions = _predictions(read_json(args.predictions))

    result = evaluate_benchmark(cases, predictions)
    result["checkpoint"] = str(checkpoint)
    result["evaluation_source"] = "fireagent_bench.evaluate_benchmark"
    write_json(output, result)
    plan["ok"] = True
    plan["case_count"] = result.get("case_count")
    plan["metric_summary"] = result.get("metric_summary")
    print(json.dumps(plan, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
