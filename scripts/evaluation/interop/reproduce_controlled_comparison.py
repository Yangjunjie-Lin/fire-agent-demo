#!/usr/bin/env python3
"""Formal closed-book interop smoke entry (no paid API, no forged baselines).

Default:
  split=test_public
  resource_track=closed_book
  paid API=false
  real-world execution=false
  formal_result=false unless model_id and controls are complete

Flow:
  export runner/evaluator → convert Track A → validate → evaluate →
  non-paper smoke comparison

When external baseline predictions are absent, writes:
  {"status": "awaiting_external_predictions"}
and never promotes dummy fixtures into a formal leaderboard.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]


def _run(cmd: list[str], *, dry_run: bool) -> int:
    print("+", " ".join(cmd))
    if dry_run:
        return 0
    return int(subprocess.run(cmd, cwd=REPO_ROOT).returncode)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--split",
        default="test_public",
        choices=("test_public", "seed_curated", "challenge", "dev"),
    )
    parser.add_argument(
        "--resource-track",
        default="closed_book",
        choices=("closed_book", "shared_corpus", "external_corpus"),
    )
    parser.add_argument(
        "--cases",
        type=Path,
        default=None,
        help="Override cases JSONL (default: benchmarks/.../<split>.jsonl)",
    )
    parser.add_argument(
        "--native-predictions",
        type=Path,
        default=None,
        help="FireAgent native predictions JSON/JSONL for Track A conversion",
    )
    parser.add_argument(
        "--model-id",
        default=None,
        help="If unset, comparison remains non-formal / unrankable for controlled track",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.resource_track != "closed_book":
        print(
            "ERROR: formal entry defaults to closed_book. "
            "shared_corpus requires verified license packaging.",
            file=sys.stderr,
        )
        return 2

    cases = args.cases or (
        REPO_ROOT / "benchmarks" / "fireagent_bench_v1" / "cases" / f"{args.split}.jsonl"
    )
    out_root = REPO_ROOT / "outputs" / "interop" / args.split
    runner = out_root / "runner"
    evaluator = out_root / "evaluator"
    predictions_dir = out_root / "predictions"
    metrics_dir = out_root / "metrics"
    report_dir = out_root / "report"
    py = sys.executable

    steps: list[list[str]] = [
        [
            py,
            "scripts/evaluation/interop/export_runner_bundle.py",
            "--cases",
            str(cases),
            "--output-dir",
            str(runner),
            "--evaluator-output-dir",
            str(evaluator),
            "--resource-track",
            "closed_book",
        ],
    ]

    native = args.native_predictions
    if native is None:
        candidates = [
            REPO_ROOT
            / "outputs"
            / "fireagent_bench_v1"
            / args.split
            / "full_system_mock_predictions.json",
            REPO_ROOT
            / "outputs"
            / "fireagent_bench_v1"
            / "seed_curated"
            / "full_system_mock_predictions.json",
        ]
        native = next((path for path in candidates if path.is_file()), None)

    track_a = predictions_dir / "fireagent_full.jsonl"
    if native is not None and native.is_file():
        steps.extend(
            [
                [
                    py,
                    "scripts/evaluation/interop/export_target_predictions.py",
                    "--input",
                    str(native),
                    "--output",
                    str(track_a),
                    "--method-id",
                    "fireagent_full",
                    "--case-id-map",
                    str(evaluator / "case_id_map.jsonl"),
                    "--output-format",
                    "jsonl",
                ],
                [
                    py,
                    "scripts/evaluation/interop/validate_predictions.py",
                    "--predictions",
                    str(track_a),
                    "--expected-cases",
                    str(runner / "input_cases.jsonl"),
                    "--schema",
                    str(REPO_ROOT / "schemas/firebench_interop_v1/prediction_schema.json"),
                ],
                [
                    py,
                    "scripts/evaluation/interop/evaluate_predictions.py",
                    "--predictions",
                    str(track_a),
                    "--evaluator-bundle",
                    str(evaluator),
                    "--output",
                    str(metrics_dir / "fireagent_full.metrics.json"),
                    "--split",
                    args.split,
                ],
            ]
        )
    else:
        awaiting = {
            "status": "awaiting_native_predictions",
            "split": args.split,
            "resource_track": "closed_book",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "note": "Provide --native-predictions or run FireAgent mock first.",
        }
        if not args.dry_run:
            predictions_dir.mkdir(parents=True, exist_ok=True)
            (predictions_dir / "awaiting_native_predictions.json").write_text(
                json.dumps(awaiting, indent=2) + "\n", encoding="utf-8"
            )

    for cmd in steps:
        code = _run(cmd, dry_run=args.dry_run)
        if code != 0:
            return code

    external_status: dict[str, Any] = {
        "status": "awaiting_external_predictions",
        "split": args.split,
        "resource_track": "closed_book",
        "formal_result": False,
        "rankable": False,
        "paid_api_used": False,
        "real_world_execution_allowed": False,
        "model_id": args.model_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "note": (
            "Dummy fixtures must not enter formal leaderboards. "
            "Provide external prediction JSONL under predictions/ to continue."
        ),
    }
    if not args.dry_run:
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "external_baseline_status.json").write_text(
            json.dumps(external_status, indent=2) + "\n", encoding="utf-8"
        )

    metric_files = (
        sorted(metrics_dir.glob("*.metrics.json")) if metrics_dir.exists() else []
    )
    if metric_files and not args.dry_run:
        _run(
            [
                py,
                "scripts/evaluation/interop/build_comparison_report.py",
                "--metrics",
                *[str(path) for path in metric_files],
                "--output-dir",
                str(report_dir / "smoke"),
                "--allow-unrankable-only",
            ],
            dry_run=False,
        )

    print(json.dumps(external_status, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
