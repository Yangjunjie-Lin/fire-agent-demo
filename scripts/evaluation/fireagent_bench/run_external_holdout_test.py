#!/usr/bin/env python3
"""Run external holdout evaluation: pipeline sees input only; gold used offline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fire_agent_demo.evaluation.fireagent_bench.evaluator import evaluate_benchmark
from fire_agent_demo.evaluation.fireagent_bench.runner import run_benchmark

REPO_ROOT = Path(__file__).resolve().parents[3]
CASES_DIR = REPO_ROOT / "tests/evaluation/fireagent_bench/cases"
RESULTS_DIR = REPO_ROOT / "tests/evaluation/fireagent_bench/results"
SEED_RESULTS_DIR = RESULTS_DIR / "seed_curated"
REPORTS_DIR = REPO_ROOT / "tests/evaluation/fireagent_bench/reports"

SELF_EVAL_CASES = CASES_DIR / "fireagent_bench_seed_curated.jsonl"
EXTERNAL_CASES = CASES_DIR / "fireagent_bench_external_holdout.jsonl"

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
    path.write_text(
        "\n".join(json.dumps(case, ensure_ascii=False) for case in cases) + "\n",
        encoding="utf-8",
    )


def build_external_holdout_cases(*, include_dev: bool = True) -> list[dict]:
    sources = [
        CASES_DIR / "fireagent_bench_test_public.jsonl",
        CASES_DIR / "fireagent_bench_challenge.jsonl",
    ]
    if include_dev:
        sources.insert(0, CASES_DIR / "fireagent_bench_dev.jsonl")
    cases: list[dict] = []
    seen: set[str] = set()
    for source in sources:
        for case in _load_jsonl(source):
            case_id = str(case.get("case_id") or "")
            if not case_id or case_id in seen:
                continue
            seen.add(case_id)
            holdout = dict(case)
            cases.append(holdout)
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
    external: dict,
    gate_ok: bool,
    gate_failures: list[str],
    output_path: Path,
) -> None:
    self_metrics = (
        _leaderboard_metrics(self_eval)
        if self_eval.get("leaderboard_table")
        else {}
    )
    external_metrics = _leaderboard_metrics(external)
    labeled_count = int(external_metrics.get("action_f1_labeled_case_count") or 0)
    if labeled_count <= 0:
        external_action_f1_line = "N/A (0 labeled cases)"
    else:
        external_action_f1_line = (
            f"{float(external_metrics.get('action_f1_labeled', external_metrics.get('action_f1', 0.0))):.4f} "
            f"({labeled_count} cases)"
        )
    external_splits = _split_breakdown(
        external,
        case_splits={
            str(case["case_id"]): str(case.get("split") or "unknown")
            for case in _load_jsonl(EXTERNAL_CASES)
        },
    )

    lines = [
        "# FireAgent-Bench External Holdout Report",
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
                "`results/seed_curated/full_system_mock.json` for the current "
                "50-case seed_curated gate metrics.",
            ]
        )
    lines.extend(
        [
            "",
            "## External holdout (input-only pipeline)",
            "",
            "Pipeline execution uses only `input.scenario` (+ optional dynamic snapshots). "
            "Gold labels are used only in offline evaluation.",
            "",
            "External holdout contains 322 input scenarios (when dev split is included). "
            "It evaluates risk extraction, routing behavior, output contract adherence, "
            "and critical safety failure rate. It currently contains zero cases with "
            "action-level gold labels. Therefore, action F1 on the full holdout must not "
            "be interpreted as action recommendation quality.",
            "",
            "Note: `test_public` legacy E2E cases often have empty sparse gold for "
            "risk/routing labels; non-empty predictions therefore score 0 F1 on those fields. "
            "Use the `dev` split breakdown for routing/risk generalization metrics.",
            "",
            "| Metric | Value |",
            "| --- | ---: |",
            f"| Cases | {external_metrics.get('case_count', external.get('case_count', 0))} |",
            f"| Raw score | {external_metrics.get('raw_safety_gated_overall_score', 0):.4f} |",
            f"| Label-aware score | {external_metrics.get('label_aware_safety_gated_score', 0):.4f} |",
            f"| Risk signal F1 | {external_metrics.get('risk_signal_f1', 0):.4f} |",
            f"| Routing F1 | {external_metrics.get('routing_f1', 0):.4f} |",
            f"| Action F1 (full holdout; not action-oracle) | {external_metrics.get('action_f1', 0):.4f} |",
            f"| Action F1 (labeled cases only) | {external_action_f1_line} |",
            f"| Strict output pass | {external_metrics.get('final_output_strict_pass_rate', 0):.4f} |",
            f"| CFR | {external_metrics.get('critical_failure_rate', 0):.4f} |",
            "",
            "### Split breakdown",
            "",
            "| Split | Cases | Raw | Risk F1 | Routing F1 | Strict | CFR |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for split, stats in sorted(external_splits.items()):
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
        help="Exclude dev split (300 cases) from external holdout.",
    )
    parser.add_argument(
        "--skip-self-eval",
        action="store_true",
        help="Skip seed_curated self-eval gate and only run external holdout.",
    )
    args = parser.parse_args()

    holdout_cases = build_external_holdout_cases(include_dev=not args.skip_dev)
    _write_jsonl(EXTERNAL_CASES, holdout_cases)

    gate_ok = True
    gate_failures: list[str] = []
    self_eval_result: dict = {}

    if not args.skip_self_eval:
        self_predictions = run_benchmark(
            _load_jsonl(SELF_EVAL_CASES),
            method="full_system",
            llm_mode=args.llm_mode,
        )
        self_pred_path = SEED_RESULTS_DIR / "full_system_mock_predictions.json"
        self_eval_path = SEED_RESULTS_DIR / "full_system_mock.json"
        SEED_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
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

    external_predictions = run_benchmark(
        holdout_cases,
        method="full_system",
        llm_mode=args.llm_mode,
    )
    external_pred_path = RESULTS_DIR / "full_system_external_holdout_predictions.json"
    external_eval_path = RESULTS_DIR / "full_system_external_holdout.json"
    external_pred_path.write_text(
        json.dumps(
            {"predictions": external_predictions},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    external_eval_result = evaluate_benchmark(
        holdout_cases,
        external_predictions,
    )
    external_eval_path.write_text(
        json.dumps(external_eval_result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    report_path = REPORTS_DIR / "external_holdout_report.md"
    if self_eval_result:
        _write_report(
            self_eval=self_eval_result,
            external=external_eval_result,
            gate_ok=gate_ok,
            gate_failures=gate_failures,
            output_path=report_path,
        )
    else:
        _write_report(
            self_eval={},
            external=external_eval_result,
            gate_ok=True,
            gate_failures=["self-eval skipped"],
            output_path=report_path,
        )

    external_metrics = _leaderboard_metrics(external_eval_result)
    print(f"External holdout cases: {len(holdout_cases)}")
    print(f"External raw score: {external_metrics.get('raw_safety_gated_overall_score', 0):.4f}")
    print(f"External risk F1: {external_metrics.get('risk_signal_f1', 0):.4f}")
    print(f"External routing F1: {external_metrics.get('routing_f1', 0):.4f}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
