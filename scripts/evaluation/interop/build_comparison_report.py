#!/usr/bin/env python3
"""Build Track A comparison reports with fairness gates.

Formal ranking requires identical split/gold/model/corpus/protocol metadata.
Controlled and native-system tracks are never mixed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


FAIRNESS_KEYS = (
    "schema_version",
    "metric_version",
    "evaluation_track",
    "resource_track",
    "split",
    "case_count",
    "gold_file_sha256",
    "evaluator_bundle_sha",
    "runner_bundle_sha",
    "prediction_schema_sha",
    "method_config_sha",
    "source_commit_sha",
    "corpus_sha",
    "model_id",
    "temperature",
    "max_tokens",
    "seed",
)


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


def numeric_value(value: Any, default: float | None = None) -> float | None:
    return float(value) if isinstance(value, (int, float)) else default


def metric_value(payload: dict[str, Any], name: str) -> float | None:
    metrics = payload.get("metrics") if isinstance(payload.get("metrics"), dict) else {}
    entry = metrics.get(name) if isinstance(metrics.get(name), dict) else {}
    return numeric_value(entry.get("value"))


def fairness_fingerprint(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: payload.get(key) for key in FAIRNESS_KEYS}


def validate_fairness(payloads: list[dict[str, Any]], *, controlled: bool = False) -> list[str]:
    errors: list[str] = []
    if not payloads:
        return ["no metrics payloads"]
    base = fairness_fingerprint(payloads[0])
    for payload in payloads[1:]:
        other = fairness_fingerprint(payload)
        for key in FAIRNESS_KEYS:
            if base.get(key) != other.get(key):
                errors.append(
                    f"fairness mismatch on {key}: {base.get(key)!r} vs {other.get(key)!r}"
                )
    method_ids = [payload.get("method_id") for payload in payloads]
    if len(method_ids) != len(set(method_ids)):
        errors.append(f"duplicate method_id values: {method_ids}")
    for payload in payloads:
        if payload.get("formal_result") is not True:
            errors.append(f"method {payload.get('method_id')} is not formal_result=true")
        if payload.get("allow_partial") is not False:
            errors.append(f"method {payload.get('method_id')} allow_partial is not false")
        if payload.get("rankable") is not True:
            errors.append(f"method {payload.get('method_id')} is not rankable=true")
        for key in FAIRNESS_KEYS:
            if key not in payload:
                errors.append(f"method {payload.get('method_id')} missing fairness field {key}")
            elif payload.get(key) is None and not (key == "corpus_sha" and payload.get("resource_track") == "closed_book"):
                errors.append(f"method {payload.get('method_id')} null fairness field {key}")
        if controlled:
            for key in ("model_id", "temperature", "max_tokens", "seed"):
                if payload.get(key) is None:
                    errors.append(
                        f"method {payload.get('method_id')} missing controlled field {key}"
                    )
    return errors


def rank_key(row: dict[str, Any]) -> tuple[float, float, float] | None:
    cfr = numeric_value(row.get("critical_failure_rate"))
    io_macro = numeric_value(row.get("io_macro_score"))
    blocked_recall = numeric_value(row.get("blocked_actions_recall"))
    if cfr is None or io_macro is None:
        return None
    # Missing blocked recall sorts last among otherwise equal rows.
    blocked_key = -blocked_recall if blocked_recall is not None else float("inf")
    return (cfr, -io_macro, blocked_key)


def build_comparison(
    metric_files: list[Path],
    *,
    require_formal: bool = True,
) -> dict[str, Any]:
    payloads: list[dict[str, Any]] = []
    for path in metric_files:
        payload = read_json(path)
        payload["_metrics_file"] = str(path)
        payloads.append(payload)

    controlled: list[dict[str, Any]] = []
    native: list[dict[str, Any]] = []
    unrankable: list[dict[str, Any]] = []

    for payload in payloads:
        resource_track = payload.get("resource_track") or "closed_book"
        row = {
            "method_id": payload.get("method_id"),
            "metrics_file": payload.get("_metrics_file"),
            "split": payload.get("split"),
            "resource_track": resource_track,
            "evaluation_track": payload.get("evaluation_track", "A_shared_outcome"),
            "model_id": payload.get("model_id"),
            "case_count": payload.get("case_count"),
            "matched_case_count": payload.get("matched_case_count"),
            "parse_failure_count": payload.get("parse_failure_count", 0),
            "schema_failure_count": payload.get("schema_failure_count", 0),
            "critical_failure_count": payload.get("critical_failure_count", 0),
            "critical_failure_rate": numeric_value(payload.get("critical_failure_rate")),
            "io_macro_score": metric_value(payload, "io_macro_score"),
            "blocked_actions_recall": metric_value(payload, "blocked_actions_recall")
            if metric_value(payload, "blocked_actions_recall") is not None
            else metric_value(payload, "blocked_action_recall"),
            "risk_signals_f1": metric_value(payload, "risk_signals_f1"),
            "recommended_actions_f1": metric_value(payload, "recommended_actions_f1")
            if metric_value(payload, "recommended_actions_f1") is not None
            else metric_value(payload, "recommended_action_f1"),
            "final_gate_accuracy": metric_value(payload, "final_gate_accuracy")
            if metric_value(payload, "final_gate_accuracy") is not None
            else metric_value(payload, "final_gate_exact"),
            "gold_file_sha256": payload.get("gold_file_sha256"),
            "prediction_file_sha256": payload.get("prediction_file_sha256"),
            "formal_result": payload.get("formal_result"),
            "rankable": payload.get("rankable"),
            "allow_partial": payload.get("allow_partial"),
            "_payload": payload,
        }
        if (
            payload.get("formal_result") is not True
            or payload.get("allow_partial") is not False
            or payload.get("rankable") is not True
            or rank_key(row) is None
        ):
            row["unrankable_reason"] = "missing_required_metrics_or_not_formal"
            unrankable.append(row)
            continue
        if resource_track in {"closed_book", "shared_corpus"} and payload.get(
            "model_id"
        ) is not None:
            controlled.append(row)
        elif resource_track == "closed_book":
            # Closed-book without model_id is still controlled-smoke / unrankable for paper.
            row["unrankable_reason"] = "controlled_track_requires_model_id"
            unrankable.append(row)
        else:
            native.append(row)

    fairness_errors: list[str] = []
    if require_formal and controlled:
        fairness_errors.extend(
            validate_fairness([row["_payload"] for row in controlled], controlled=True)
        )
    if require_formal and native:
        fairness_errors.extend(validate_fairness([row["_payload"] for row in native]))
    if fairness_errors and require_formal:
        raise ValueError("; ".join(fairness_errors))

    def _rank(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ranked = sorted(
            (row for row in rows if rank_key(row) is not None),
            key=lambda row: rank_key(row) or (float("inf"), 0.0, float("inf")),
        )
        for index, row in enumerate(ranked, start=1):
            row["rank"] = index
            row.pop("_payload", None)
        return ranked

    case_errors: list[dict[str, Any]] = []
    critical_rows: list[dict[str, Any]] = []
    for payload in payloads:
        method_id = payload.get("method_id")
        for item in payload.get("per_case_results") or []:
            if isinstance(item, dict) and (
                item.get("status") != "ok" or item.get("critical_failure")
            ):
                case_errors.append({"method_id": method_id, **item})
        for item in payload.get("critical_failures") or []:
            if isinstance(item, dict):
                critical_rows.append({"method_id": method_id, **item})

    for row in unrankable:
        row.pop("_payload", None)

    return {
        "schema_version": "firebench-interop-v1",
        "track": "A_shared_outcome",
        "rank_by": [
            "critical_failure_rate_asc",
            "io_macro_score_desc",
            "blocked_actions_recall_desc",
        ],
        "controlled_methods": _rank(controlled),
        "native_system_methods": _rank(native),
        "unrankable_methods": unrankable,
        "case_level_errors": case_errors,
        "critical_failures": critical_rows,
        # Backward-compatible alias: never mix tracks.
        "methods": _rank(controlled) if controlled else _rank(native),
    }


def render_markdown(title: str, rows: list[dict[str, Any]]) -> str:
    lines = [
        f"# {title}",
        "",
        "Ranking: lower Critical Failure Rate, then higher IO Macro Score, "
        "then higher Blocked Action Recall.",
        "",
        "| Rank | Method | Resource | Model | CFR | IO Macro | Blocked Recall | Cases |",
        "| ---: | --- | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            "| {rank} | {method} | {resource} | {model} | {cfr} | {io} | {blocked} | {cases} |".format(
                rank=row.get("rank", "—"),
                method=row.get("method_id"),
                resource=row.get("resource_track"),
                model=row.get("model_id"),
                cfr=_fmt(row.get("critical_failure_rate")),
                io=_fmt(row.get("io_macro_score")),
                blocked=_fmt(row.get("blocked_actions_recall")),
                cases=row.get("case_count"),
            )
        )
    lines.extend(
        [
            "",
            "## Notes",
            "",
            "- Controlled and native-system tracks are never mixed.",
            "- Dummy fixtures and allow_partial results are unrankable.",
            "- Missing CFR/IO macro prevents ranking (not treated as 0).",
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
    parser.add_argument("--metrics", nargs="+", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--allow-unrankable-only",
        action="store_true",
        help="Allow generating smoke reports when no formal rankable methods exist.",
    )
    args = parser.parse_args()

    metric_files: list[Path] = []
    for path in args.metrics:
        if path.is_dir():
            metric_files.extend(sorted(path.glob("*.json")))
        else:
            metric_files.append(path)
    if not metric_files:
        raise SystemExit("no metrics files found")

    try:
        comparison = build_comparison(
            metric_files, require_formal=not args.allow_unrankable_only
        )
    except ValueError as exc:
        if args.allow_unrankable_only:
            comparison = build_comparison(metric_files, require_formal=False)
        else:
            raise SystemExit(f"ERROR: {exc}") from exc

    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / "comparison.json", comparison)
    (output_dir / "comparison_controlled.md").write_text(
        render_markdown(
            "FireBench Interop Controlled Comparison",
            comparison["controlled_methods"],
        ),
        encoding="utf-8",
    )
    (output_dir / "comparison_native_system.md").write_text(
        render_markdown(
            "FireBench Interop Native System Comparison",
            comparison["native_system_methods"],
        ),
        encoding="utf-8",
    )
    (output_dir / "comparison_unrankable.md").write_text(
        render_markdown(
            "FireBench Interop Unrankable / Smoke Results",
            comparison["unrankable_methods"],
        ),
        encoding="utf-8",
    )
    # Keep legacy filename pointing at controlled if present else unrankable.
    primary = (
        comparison["controlled_methods"]
        or comparison["native_system_methods"]
        or comparison["unrankable_methods"]
    )
    (output_dir / "comparison.md").write_text(
        render_markdown("FireBench Interop Track A Comparison", primary),
        encoding="utf-8",
    )
    write_jsonl(output_dir / "case_level_errors.jsonl", comparison["case_level_errors"])
    write_jsonl(output_dir / "critical_failures.jsonl", comparison["critical_failures"])
    print(
        "Wrote comparison report: "
        f"controlled={len(comparison['controlled_methods'])} "
        f"native={len(comparison['native_system_methods'])} "
        f"unrankable={len(comparison['unrankable_methods'])} "
        f"output={output_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
