#!/usr/bin/env python3
"""Bootstrap CI and paired comparison analysis from evaluation JSON files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.control_planes.evaluation.common.numeric_helpers import numeric_value
from fire_agent_demo.control_planes.evaluation.fireagent_bench.statistics.bootstrap import (
    bootstrap_ci,
    holm_correction,
    paired_bootstrap_test,
)


def per_case_scores(path: Path, metric: str) -> dict[str, float]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, float] = {}
    for row in payload.get("per_case_results") or []:
        cid = str(row.get("case_id") or "")
        value = numeric_value(row.get(metric), row.get("overall_score"))
        if cid and value is not None:
            out[cid] = float(value)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluations", nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--metric", default="overall_score")
    parser.add_argument("--bootstrap-samples", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=20260710)
    args = parser.parse_args()
    eval_paths = [Path(p) for p in args.evaluations]
    reports = []
    for path in eval_paths:
        scores = list(per_case_scores(path, args.metric).values())
        reports.append(
            {
                "evaluation": str(path),
                "method": json.loads(path.read_text(encoding="utf-8")).get("method"),
                "bootstrap": bootstrap_ci(
                    scores, samples=args.bootstrap_samples, seed=args.seed
                ),
            }
        )
    comparison: dict = {"comparison_available": False, "reason": "at_least_two_methods_required"}
    if len(eval_paths) >= 2:
        a = per_case_scores(eval_paths[0], args.metric)
        b = per_case_scores(eval_paths[1], args.metric)
        shared = sorted(set(a) & set(b))
        if len(shared) == len(a) == len(b) and shared:
            comparison = paired_bootstrap_test(
                [a[c] for c in shared],
                [b[c] for c in shared],
                samples=args.bootstrap_samples,
                seed=args.seed,
            )
            comparison["method_a"] = eval_paths[0].name
            comparison["method_b"] = eval_paths[1].name
        else:
            comparison = {"comparison_available": False, "reason": "paired_case_ids_required"}
    output = {
        "schema": "fireagent_bench_statistics_v1",
        "metric": args.metric,
        "bootstrap_seed": args.seed,
        "methods": reports,
        "paired_comparison": comparison,
        "multiple_comparison": {
            "available": False,
            "reason": "requires_multiple_paired_p_values",
            "holm_example": holm_correction({"m1": 0.04, "m2": 0.01}),
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
