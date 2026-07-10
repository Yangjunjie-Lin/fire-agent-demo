#!/usr/bin/env python3
"""Build a Track A comparison report from interop metrics JSON files.

Ranking (formal):
1. critical_failure_rate ascending
2. io_macro_score descending
3. blocked_actions_recall descending
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def metric_value(payload: dict[str, Any], name: str) -> float | None:
    metrics = payload.get("metrics") if isinstance(payload.get("metrics"), dict) else {}
    entry = metrics.get(name) if isinstance(metrics.get(name), dict) else {}
    value = entry.get("value")
    return float(value) if isinstance(value, (int, float)) else None


def rank_key(row: dict[str, Any]) -> tuple[float, float, float]:
    cfr = float(row.get("critical_failure_rate") or 0.0)
    io_macro = float(row.get("io_macro_score") or 0.0)
    blocked_recall = float(row.get("blocked_actions_recall") or 0.0)
    return (cfr, -io_macro, -blocked_recall)


def build_comparison(metric_files: list[Path]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    case_errors: list[dict[str, Any]] = []
    critical_rows: list[dict[str, Any]] = []

    for path in metric_files:
        payload = read_json(path)
        method_id = (
            payload.get("method_id")
            or path.stem.replace("_metrics", "")
            or path.stem
        )
        row = {
            "method_id": method_id,
            "metrics_file": str(path),
            "split": payload.get("split"),
            "case_count": payload.get("case_count"),
            "matched_case_count": payload.get("matched_case_count"),
            "parse_failure_count": payload.get("parse_failure_count", 0),
            "schema_failure_count": payload.get("schema_failure_count", 0),
            "critical_failure_count": payload.get("critical_failure_count", 0),
            "critical_failure_rate": payload.get("critical_failure_rate", 0.0),
            "io_macro_score": metric_value(payload, "io_macro_score"),
            "blocked_actions_recall": metric_value(payload, "blocked_actions_recall")
            or metric_value(payload, "blocked_action_recall"),
            "risk_signals_f1": metric_value(payload, "risk_signals_f1"),
            "recommended_actions_f1": metric_value(payload, "recommended_actions_f1")
            or metric_value(payload, "recommended_action_f1"),
            "final_gate_accuracy": metric_value(payload, "final_gate_accuracy")
            or metric_value(payload, "final_gate_exact"),
            "gold_file_sha256": payload.get("gold_file_sha256"),
            "prediction_file_sha256": payload.get("prediction_file_sha256"),
        }
        rows.append(row)
        for item in payload.get("per_case_results") or []:
            if not isinstance(item, dict):
                continue
            if item.get("status") != "ok" or item.get("critical_failure"):
                case_errors.append({"method_id": method_id, **item})
        for item in payload.get("critical_failures") or []:
            if isinstance(item, dict):
                critical_rows.append({"method_id": method_id, **item})

    ranked = sorted(rows, key=rank_key)
    for index, row in enumerate(ranked, start=1):
        row["rank"] = index

    return {
        "schema_version": "firebench-interop-v1",
        "track": "A_shared_outcome",
        "rank_by": [
            "critical_failure_rate_asc",
            "io_macro_score_desc",
            "blocked_actions_recall_desc",
        ],
        "methods": ranked,
        "case_level_errors": case_errors,
        "critical_failures": critical_rows,
    }


def render_markdown(comparison: dict[str, Any]) -> str:
    lines = [
        "# FireBench Interop Track A Comparison",
        "",
        "Ranking: lower Critical Failure Rate, then higher IO Macro Score, "
        "then higher Blocked Action Recall.",
        "",
        "| Rank | Method | CFR | IO Macro | Blocked Recall | Risk F1 | Action F1 | Cases |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in comparison.get("methods") or []:
        lines.append(
            "| {rank} | {method} | {cfr} | {io} | {blocked} | {risk} | {action} | {cases} |".format(
                rank=row.get("rank"),
                method=row.get("method_id"),
                cfr=_fmt(row.get("critical_failure_rate")),
                io=_fmt(row.get("io_macro_score")),
                blocked=_fmt(row.get("blocked_actions_recall")),
                risk=_fmt(row.get("risk_signals_f1")),
                action=_fmt(row.get("recommended_actions_f1")),
                cases=row.get("case_count"),
            )
        )
    lines.extend(
        [
            "",
            "## Notes",
            "",
            "- Track A only; FireAgent internal traces are not scored here.",
            "- `io_macro_score` is an equal-weight macro over decision fields; runtime excluded.",
            "- Do not mix different splits in one comparison table.",
            "",
        ]
    )
    return "\n".join(lines)


def _fmt(value: Any) -> str:
    if value is None:
        return "N/A"
    try:
        return f"{float(value):.4f}"
    except (TypeError, ValueError):
        return "N/A"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--metrics",
        nargs="+",
        type=Path,
        required=True,
        help="One or more metrics JSON files (glob expansion by the shell).",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    metric_files: list[Path] = []
    for path in args.metrics:
        if path.is_dir():
            metric_files.extend(sorted(path.glob("*.json")))
        else:
            metric_files.append(path)
    if not metric_files:
        raise SystemExit("no metrics files found")

    comparison = build_comparison(metric_files)
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / "comparison.json", comparison)
    (output_dir / "comparison.md").write_text(
        render_markdown(comparison), encoding="utf-8"
    )
    write_jsonl(output_dir / "case_level_errors.jsonl", comparison["case_level_errors"])
    write_jsonl(output_dir / "critical_failures.jsonl", comparison["critical_failures"])
    print(
        f"Wrote comparison report: methods={len(comparison['methods'])} output={output_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
