#!/usr/bin/env python3
"""Formal closed-book interop entry with formal/smoke physical isolation."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.evaluation.interop.method_run_manifest import (
    build_method_run_manifest,
    controlled_metadata_complete,
    is_mock_method_run,
    sha256_file,
    write_method_run_manifest,
)
from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)


def git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
        ).strip()
    except Exception:
        return "unknown"


def _run(cmd: list[str], *, dry_run: bool) -> int:
    print("+", " ".join(cmd))
    if dry_run:
        return 0
    return int(subprocess.run(cmd, cwd=REPO_ROOT).returncode)


def bundle_sha(path: Path) -> str | None:
    manifest = path / "manifest.json"
    return sha256_file(manifest) if manifest.is_file() else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", default="test_public")
    parser.add_argument("--resource-track", default="closed_book")
    parser.add_argument("--cases", type=Path, default=None)
    parser.add_argument("--native-predictions", type=Path, default=None)
    parser.add_argument("--method-id", default="fireagent_full")
    parser.add_argument("--model-id", default=None)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--max-tokens", type=int, default=1024)
    parser.add_argument("--seed", type=int, default=20260710)
    parser.add_argument("--mode", choices=("smoke", "formal"), default="smoke")
    parser.add_argument("--dry-run", action="store_true")
    add_path_root_arguments(parser)
    args = parser.parse_args()

    if args.resource_track != "closed_book":
        print("ERROR: only closed_book supported in this entrypoint", file=sys.stderr)
        return 2

    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)

    cases = args.cases or (
        REPO_ROOT / "benchmarks" / "fireagent_bench_v1" / "cases" / f"{args.split}.jsonl"
    )
    method_id = args.method_id
    model_id = args.model_id or "mock_offline"
    agent_brain_mode = "llm_mock" if "mock" in model_id.lower() else "llm_api"
    is_mock, mock_reason = is_mock_method_run(
        method_id=method_id,
        model_id=model_id,
        agent_brain_mode=agent_brain_mode,
    )
    effective_mode = "smoke" if is_mock else args.mode
    if args.mode == "formal" and is_mock:
        print(
            "WARNING: mock/fixture runs are isolated under smoke/; formal_result=false",
            file=sys.stderr,
        )

    root = remap_under_root(
        REPO_ROOT / "outputs" / "interop" / args.split / effective_mode,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    runner = root / "runner"
    evaluator = root / "evaluator"
    predictions_dir = root / "predictions"
    method_runs_dir = root / "method_runs"
    metrics_dir = root / "metrics"
    reports_dir = root / "reports"
    py = sys.executable
    schema = REPO_ROOT / "schemas/firebench_interop_v1/prediction_schema.json"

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
        native = remap_under_root(
            REPO_ROOT / "outputs/fireagent_bench_v1" / args.split / "full_system_mock_predictions.json",
            kind="output",
            output_root=output_root,
            artifact_root=artifact_root,
            repo_root=REPO_ROOT,
        )
        if not native.is_file():
            native = None
    else:
        native = remap_under_root(
            native,
            kind="output",
            output_root=output_root,
            artifact_root=artifact_root,
            repo_root=REPO_ROOT,
        )
    method_id = args.method_id
    track_a = predictions_dir / f"{method_id}.jsonl"
    metrics_out = metrics_dir / f"{method_id}.metrics.json"
    method_run_path = method_runs_dir / f"{method_id}.json"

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
                    method_id,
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
                    str(schema),
                    "--require-fbpub-ids",
                    *(["--formal"] if args.mode == "formal" else []),
                ],
            ]
        )
    else:
        status = {
            "status": "awaiting_native_predictions",
            "split": args.split,
            "mode": args.mode,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        }
        if not args.dry_run:
            predictions_dir.mkdir(parents=True, exist_ok=True)
            (predictions_dir / "awaiting_native_predictions.json").write_text(
                json.dumps(status, indent=2) + "\n", encoding="utf-8"
            )
        print(json.dumps(status, indent=2))
        return 0

    for cmd in steps:
        if _run(cmd, dry_run=args.dry_run) != 0:
            return 1

    gold_path = evaluator / "gold_labels.jsonl"
    runner_sha = bundle_sha(runner)
    evaluator_sha = bundle_sha(evaluator)
    manifest = build_method_run_manifest(
        method_id=method_id,
        split=args.split,
        resource_track="closed_book",
        evaluation_track="A_shared_outcome",
        model_id=model_id,
        agent_brain_mode=agent_brain_mode,
        temperature=args.temperature if effective_mode == "formal" else None,
        max_tokens=args.max_tokens if effective_mode == "formal" else None,
        seed=args.seed if effective_mode == "formal" else None,
        runner_bundle_sha=runner_sha,
        evaluator_bundle_sha=evaluator_sha,
        gold_file_sha256=sha256_file(gold_path),
        prediction_schema_sha=sha256_file(schema),
        corpus_sha=None,
        source_commit_sha=git_sha(),
        formal_result=not is_mock and effective_mode == "formal",
        rankable=not is_mock and effective_mode == "formal",
        unrankable_reason=mock_reason if is_mock else None,
    )
    if not args.dry_run:
        write_method_run_manifest(method_run_path, manifest)

    complete, reason = controlled_metadata_complete(manifest)
    formal = effective_mode == "formal" and complete and not is_mock
    eval_cmd = [
        py,
        "scripts/evaluation/interop/evaluate_predictions.py",
        "--predictions",
        str(track_a),
        "--evaluator-bundle",
        str(evaluator),
        "--runner-bundle",
        str(runner),
        "--method-run-manifest",
        str(method_run_path),
        "--output",
        str(metrics_out),
        "--split",
        args.split,
    ]
    if formal:
        eval_cmd.append("--formal")
    else:
        eval_cmd.append("--allow-partial")
    if _run(eval_cmd, dry_run=args.dry_run) != 0 and formal:
        return 1

    external_status: dict[str, Any] = {
        "status": "awaiting_external_predictions",
        "split": args.split,
        "mode": effective_mode,
        "requested_mode": args.mode,
        "formal_result": formal,
        "rankable": formal,
        "unrankable_reason": (
            mock_reason
            if is_mock
            else (None if formal else (reason or "smoke_or_missing_controlled_metadata"))
        ),
        "method_id": method_id,
        "model_id": model_id,
        "agent_brain_mode": agent_brain_mode,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    if not args.dry_run:
        reports_dir.mkdir(parents=True, exist_ok=True)
        (reports_dir / "external_baseline_status.json").write_text(
            json.dumps(external_status, indent=2) + "\n", encoding="utf-8"
        )

    if not args.dry_run and metrics_out.is_file():
        compare_cmd = [
            py,
            "scripts/evaluation/interop/build_comparison_report.py",
            "--metrics",
            str(metrics_out),
            "--output-dir",
            str(reports_dir),
        ]
        if args.mode == "smoke" or is_mock:
            compare_cmd.append("--allow-unrankable-only")
        if _run(compare_cmd, dry_run=False) != 0 and args.mode == "formal":
            return 1

    print(json.dumps(external_status, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
