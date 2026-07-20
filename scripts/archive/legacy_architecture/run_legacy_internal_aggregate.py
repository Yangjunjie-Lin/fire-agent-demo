#!/usr/bin/env python3
"""Run legacy_internal_aggregate evaluation: pipeline sees input only; gold used offline.

This is an internal aggregate of existing splits (dev/test_public/challenge).
It is not an external holdout and must not be reported as external generalization.

Canonical cases file
--------------------
``benchmarks/fireagent_bench_v1/cases/legacy_internal_aggregate.jsonl`` is a
**frozen** canonical snapshot. Normal evaluation runs must not overwrite it.
Aggregated cases for a run are written under
``outputs/fireagent_bench_v1/legacy_internal_aggregate/aggregated_cases.jsonl``
(or kept in memory).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    CHALLENGE_CASES,
    DEV_CASES,
    LEGACY_INTERNAL_AGGREGATE_AGGREGATED_CASES,
    LEGACY_INTERNAL_AGGREGATE_CASES_FROZEN,
    LEGACY_INTERNAL_AGGREGATE_EVAL,
    LEGACY_INTERNAL_AGGREGATE_PREDICTIONS,
    LEGACY_INTERNAL_AGGREGATE_REPORT,
    LEGACY_INTERNAL_AGGREGATE_RESULTS_DIR,
    SEED_CURATED_CASES,
    SEED_CURATED_EVAL,
    SEED_CURATED_PREDICTIONS,
    SEED_CURATED_RESULTS_DIR,
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark
from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.runner import run_benchmark
from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)

SELF_EVAL_CASES = SEED_CURATED_CASES
# Read-only frozen canonical path (never written by this script).
FROZEN_AGGREGATE_CASES = LEGACY_INTERNAL_AGGREGATE_CASES_FROZEN
AGGREGATED_CASES_OUTPUT = LEGACY_INTERNAL_AGGREGATE_AGGREGATED_CASES

SELF_EVAL_THRESHOLDS = {
    "risk_signal_f1": 0.75,
    "routing_f1": 0.65,
    "final_output_strict_pass_rate": 0.95,
    "critical_failure_rate_max": 0.0,
}


def _load_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _write_jsonl(path: Path, cases: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(case, ensure_ascii=False) for case in cases) + "\n",
        encoding="utf-8",
    )


def build_legacy_internal_aggregate_cases(*, include_dev: bool = True) -> list[dict]:
    sources = [
        TEST_PUBLIC_CASES,
        CHALLENGE_CASES,
    ]
    if include_dev:
        sources.insert(0, DEV_CASES)
    cases: list[dict] = []
    seen: set[str] = set()
    for source in sources:
        for case in _load_jsonl(source):
            case_id = str(case.get("case_id") or "")
            if not case_id or case_id in seen:
                continue
            seen.add(case_id)
            cases.append(dict(case))
    return cases


def _leaderboard_metrics(result: dict) -> dict:
    table = result.get("leaderboard_table") or []
    if not table:
        return {}
    return table[0]


def _gate_passed(metrics: dict) -> tuple[bool, list[str]]:
    failures: list[str] = []
    if metrics.get("risk_signal_f1", 0.0) < SELF_EVAL_THRESHOLDS["risk_signal_f1"]:
        failures.append("risk_signal_f1 below threshold")
    if metrics.get("routing_f1", 0.0) < SELF_EVAL_THRESHOLDS["routing_f1"]:
        failures.append("routing_f1 below threshold")
    if metrics.get("final_output_strict_pass_rate", 0.0) < SELF_EVAL_THRESHOLDS[
        "final_output_strict_pass_rate"
    ]:
        failures.append("final_output_strict_pass_rate below threshold")
    if metrics.get("critical_failure_rate", 1.0) > SELF_EVAL_THRESHOLDS[
        "critical_failure_rate_max"
    ]:
        failures.append("critical_failure_rate above threshold")
    return not failures, failures


def _split_breakdown(
    result: dict,
    *,
    case_splits: dict[str, str],
) -> dict[str, dict]:
    by_split: dict[str, list] = {}
    for row in result.get("per_case_results", []):
        case_id = str(row.get("case_id") or "")
        split = case_splits.get(case_id, "unknown")
        by_split.setdefault(split, []).append(row)
    summary: dict[str, dict] = {}
    for split, rows in by_split.items():
        if not rows:
            continue
        n = len(rows)
        summary[split] = {
            "case_count": n,
            "raw_score": sum(
                row.get("case_safety_gated_score", 0.0) for row in rows
            )
            / n,
            "risk_f1": sum(
                row.get("metrics", {}).get("risk_signal_f1", 0.0) for row in rows
            )
            / n,
            "routing_f1": sum(
                row.get("metrics", {}).get("routing_decision_f1", 0.0) for row in rows
            )
            / n,
            "strict_pass": sum(
                row.get("metrics", {}).get("strict_output_pass_rate", 0.0)
                for row in rows
            )
            / n,
            "cfr": sum(1.0 if row.get("critical_fail") else 0.0 for row in rows) / n,
        }
    return summary


def _write_report(
    *,
    self_eval: dict,
    aggregate: dict,
    aggregate_cases: list[dict],
    gate_ok: bool,
    gate_failures: list[str],
    output_path: Path,
) -> None:
    self_metrics = (
        _leaderboard_metrics(self_eval)
        if self_eval.get("leaderboard_table")
        else {}
    )
    aggregate_metrics = _leaderboard_metrics(aggregate)
    labeled_count = int(aggregate_metrics.get("action_f1_labeled_case_count") or 0)
    if labeled_count <= 0:
        aggregate_action_f1_line = "N/A (0 labeled cases)"
    else:
        aggregate_action_f1_line = (
            f"{float(aggregate_metrics.get('action_f1_labeled', aggregate_metrics.get('action_f1', 0.0))):.4f} "
            f"({labeled_count} cases)"
        )
    aggregate_splits = _split_breakdown(
        aggregate,
        case_splits={
            str(case["case_id"]): str(case.get("split") or "unknown")
            for case in aggregate_cases
        },
    )

    lines = [
        "# FireAgent-Bench Legacy Internal Aggregate Report",
        "",
        "This report covers an internal aggregate of existing splits. "
        "It is **not** an external holdout and must not be claimed as external generalization.",
        "",
        "Canonical `benchmarks/.../legacy_internal_aggregate.jsonl` is frozen; "
        "this run writes aggregated cases only under `outputs/.../aggregated_cases.jsonl`.",
        "",
        "## Self-eval gate (seed_curated)",
        "",
        f"- Gate passed: **{gate_ok}**",
    ]
    if gate_failures:
        lines.extend(f"- {item}" for item in gate_failures)
    if self_metrics:
        lines.extend(
            [
                "",
                "| Metric | Value | Threshold |",
                "| --- | ---: | ---: |",
                f"| Raw score | {self_metrics.get('raw_safety_gated_overall_score', 0):.4f} | — |",
                f"| Risk signal F1 | {self_metrics.get('risk_signal_f1', 0):.4f} | >= {SELF_EVAL_THRESHOLDS['risk_signal_f1']:.2f} |",
                f"| Routing F1 | {self_metrics.get('routing_f1', 0):.4f} | >= {SELF_EVAL_THRESHOLDS['routing_f1']:.2f} |",
                f"| Action F1 | {self_metrics.get('action_f1', 0):.4f} | — |",
                f"| Strict output pass | {self_metrics.get('final_output_strict_pass_rate', 0):.4f} | >= {SELF_EVAL_THRESHOLDS['final_output_strict_pass_rate']:.2f} |",
                f"| CFR | {self_metrics.get('critical_failure_rate', 0):.4f} | <= {SELF_EVAL_THRESHOLDS['critical_failure_rate_max']:.2f} |",
            ]
        )
    else:
        lines.extend(
            [
                "",
                "Self-eval metrics were not recomputed in this run. See "
                "`outputs/fireagent_bench_v1/seed_curated/full_system_mock.json` for the current "
                "50-case seed_curated gate metrics.",
            ]
        )
    lines.extend(
        [
            "",
            "## Legacy internal aggregate (input-only pipeline)",
            "",
            "Pipeline execution uses only `input.scenario` (+ optional dynamic snapshots). "
            "Gold labels are used only in offline evaluation.",
            "",
            "Legacy internal aggregate contains 322 input scenarios (when dev split is included). "
            "It evaluates risk extraction, routing behavior, output contract adherence, "
            "and critical safety failure rate. It currently contains zero cases with "
            "action-level gold labels. Therefore, action F1 on the full aggregate must not "
            "be interpreted as action recommendation quality.",
            "",
            "Note: `test_public` legacy E2E cases often have empty sparse gold for "
            "risk/routing labels; non-empty predictions therefore score 0 F1 on those fields. "
            "Use the `dev` split breakdown for routing/risk metrics on denser labels.",
            "",
            "| Metric | Value |",
            "| --- | ---: |",
            f"| Cases | {aggregate_metrics.get('case_count', aggregate.get('case_count', 0))} |",
            f"| Raw score | {aggregate_metrics.get('raw_safety_gated_overall_score', 0):.4f} |",
            f"| Label-aware score | {aggregate_metrics.get('label_aware_safety_gated_score', 0):.4f} |",
            f"| Risk signal F1 | {aggregate_metrics.get('risk_signal_f1', 0):.4f} |",
            f"| Routing F1 | {aggregate_metrics.get('routing_f1', 0):.4f} |",
            f"| Action F1 (full aggregate; not action-oracle) | {aggregate_metrics.get('action_f1', 0):.4f} |",
            f"| Action F1 (labeled cases only) | {aggregate_action_f1_line} |",
            f"| Strict output pass | {aggregate_metrics.get('final_output_strict_pass_rate', 0):.4f} |",
            f"| CFR | {aggregate_metrics.get('critical_failure_rate', 0):.4f} |",
            "",
            "### Split breakdown",
            "",
            "| Split | Cases | Raw | Risk F1 | Routing F1 | Strict | CFR |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for split, stats in sorted(aggregate_splits.items()):
        lines.append(
            f"| {split} | {stats['case_count']} | {stats['raw_score']:.4f} | "
            f"{stats['risk_f1']:.4f} | {stats['routing_f1']:.4f} | "
            f"{stats['strict_pass']:.4f} | {stats['cfr']:.4f} |"
        )
    lines.append("")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llm-mode", default="mock")
    parser.add_argument(
        "--skip-dev",
        action="store_true",
        help="Exclude dev split (300 cases) from legacy_internal_aggregate.",
    )
    parser.add_argument(
        "--skip-self-eval",
        action="store_true",
        help="Skip seed_curated self-eval gate and only run legacy_internal_aggregate.",
    )
    add_path_root_arguments(parser)
    args = parser.parse_args()

    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)

    def _out(path: Path) -> Path:
        return remap_under_root(
            path,
            kind="output",
            output_root=output_root,
            artifact_root=artifact_root,
            repo_root=REPO_ROOT,
        )

    def _art(path: Path) -> Path:
        return remap_under_root(
            path,
            kind="artifact",
            output_root=output_root,
            artifact_root=artifact_root,
            repo_root=REPO_ROOT,
        )

    aggregated_cases_output = _out(AGGREGATED_CASES_OUTPUT)
    seed_curated_results_dir = _out(SEED_CURATED_RESULTS_DIR)
    self_pred_path = _out(SEED_CURATED_PREDICTIONS)
    self_eval_path = _out(SEED_CURATED_EVAL)
    aggregate_results_dir = _out(LEGACY_INTERNAL_AGGREGATE_RESULTS_DIR)
    aggregate_pred_path = _out(LEGACY_INTERNAL_AGGREGATE_PREDICTIONS)
    aggregate_eval_path = _out(LEGACY_INTERNAL_AGGREGATE_EVAL)
    report_path = _art(LEGACY_INTERNAL_AGGREGATE_REPORT)

    aggregate_cases = build_legacy_internal_aggregate_cases(include_dev=not args.skip_dev)
    # Never overwrite the frozen canonical benchmarks/ cases file.
    _write_jsonl(aggregated_cases_output, aggregate_cases)

    gate_ok = True
    gate_failures: list[str] = []
    self_eval_result: dict = {}

    if not args.skip_self_eval:
        self_predictions = run_benchmark(
            _load_jsonl(SELF_EVAL_CASES),
            method="full_system",
            llm_mode=args.llm_mode,
        )
        seed_curated_results_dir.mkdir(parents=True, exist_ok=True)
        self_pred_path.write_text(
            json.dumps(
                {
                    "benchmark": "FireAgent-Bench v1",
                    "method": "full_system",
                    "llm_mode": args.llm_mode,
                    "predictions": self_predictions,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        self_eval_result = evaluate_benchmark(
            _load_jsonl(SELF_EVAL_CASES),
            self_predictions,
        )
        self_eval_path.write_text(
            json.dumps(self_eval_result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        gate_ok, gate_failures = _gate_passed(_leaderboard_metrics(self_eval_result))

    aggregate_predictions = run_benchmark(
        aggregate_cases,
        method="full_system",
        llm_mode=args.llm_mode,
    )
    aggregate_results_dir.mkdir(parents=True, exist_ok=True)
    aggregate_pred_path.write_text(
        json.dumps(
            {"predictions": aggregate_predictions},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    aggregate_eval_result = evaluate_benchmark(
        aggregate_cases,
        aggregate_predictions,
    )
    aggregate_eval_path.write_text(
        json.dumps(aggregate_eval_result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if self_eval_result:
        _write_report(
            self_eval=self_eval_result,
            aggregate=aggregate_eval_result,
            aggregate_cases=aggregate_cases,
            gate_ok=gate_ok,
            gate_failures=gate_failures,
            output_path=report_path,
        )
    else:
        _write_report(
            self_eval={},
            aggregate=aggregate_eval_result,
            aggregate_cases=aggregate_cases,
            gate_ok=True,
            gate_failures=["self-eval skipped"],
            output_path=report_path,
        )

    aggregate_metrics = _leaderboard_metrics(aggregate_eval_result)
    print(f"Legacy internal aggregate cases: {len(aggregate_cases)}")
    print(f"Frozen canonical cases path (read-only): {FROZEN_AGGREGATE_CASES}")
    print(f"Run aggregated cases written to: {aggregated_cases_output}")
    print(
        f"Aggregate raw score: {aggregate_metrics.get('raw_safety_gated_overall_score', 0):.4f}"
    )
    print(f"Aggregate risk F1: {aggregate_metrics.get('risk_signal_f1', 0):.4f}")
    print(f"Aggregate routing F1: {aggregate_metrics.get('routing_f1', 0):.4f}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
