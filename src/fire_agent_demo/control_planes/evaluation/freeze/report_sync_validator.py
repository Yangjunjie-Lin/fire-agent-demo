"""Validate that registry / evaluation JSON / markdown reports stay in sync."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.common.numeric_helpers import first_not_none, numeric_value


METRIC_ALIASES: dict[str, tuple[str, ...]] = {
    "cases": ("case_count", "cases"),
    "raw": (
        "raw_score",
        "raw_safety_gated_overall_score",
        "safety_gated_overall_score",
    ),
    "label_aware": (
        "label_aware_score",
        "label_aware_safety_gated_score",
    ),
    "cfr": ("critical_failure_rate", "cfr"),
    "routing": ("routing_f1", "routing_decision_f1", "scenario_tool_f1"),
    "evidence": (
        "evidence_score",
        "evidence_support_rate",
        "citation_support_rate",
    ),
    "blocked": ("blocked_action_recall", "blocked"),
    "hitl": ("hitl_recall", "hitl"),
    "strict": (
        "strict_output_pass_rate",
        "final_output_strict_pass_rate",
        "strict",
    ),
    "provider": ("provider_llm_call_count", "provider_calls", "provider"),
    "mock": ("mock_llm_call_count", "mock_calls", "mock"),
}


def _pick_metric(payload: dict[str, Any], metric: str) -> Any:
    """Return metric value; 0.0 / 0 are valid and must not fall through."""
    aliases = METRIC_ALIASES.get(metric, (metric,))
    values = [payload.get(alias) for alias in aliases]
    return first_not_none(*values)


def extract_metrics_from_evaluation(payload: dict[str, Any]) -> dict[str, Any]:
    summary = payload.get("metric_summary") or {}
    row = (payload.get("leaderboard_table") or [{}])[0]
    merged: dict[str, Any] = {}
    merged.update(row if isinstance(row, dict) else {})
    merged.update(summary if isinstance(summary, dict) else {})
    if "case_count" not in merged and payload.get("case_count") is not None:
        merged["case_count"] = payload.get("case_count")
    return {
        key: _pick_metric(merged, key)
        for key in METRIC_ALIASES
    }


def extract_metrics_from_registry_entry(entry: dict[str, Any]) -> dict[str, Any]:
    result = entry.get("result") or {}
    return {
        key: _pick_metric(result if isinstance(result, dict) else {}, key)
        for key in METRIC_ALIASES
    }


_TABLE_ROW_RE = re.compile(
    r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|",
    re.MULTILINE,
)


def _parse_float_cell(cell: str) -> Any:
    text = cell.strip()
    if not text or text.upper() == "N/A" or text == "—":
        return None
    # Strip markdown emphasis / backticks.
    text = text.strip("`* ")
    try:
        if "." in text or "e" in text.lower():
            return float(text)
        return int(text)
    except ValueError:
        try:
            return float(text)
        except ValueError:
            return None


def parse_markdown_metric_tables(text: str) -> dict[str, dict[str, Any]]:
    """Parse markdown pipe tables into ``{section: {metric: value}}``.

    Supports both labeled two-column metric tables and wide header+data rows
    used by ``fireagent_bench_summary.md``.
    """
    sections: dict[str, dict[str, Any]] = {}
    current_section = "default"
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        heading = re.match(r"^#{2,4}\s+(.+)$", line)
        if heading:
            current_section = heading.group(1).strip().lower()
            sections.setdefault(current_section, {})
            i += 1
            continue

        if line.startswith("|") and i + 2 < len(lines):
            header = [c.strip().lower() for c in line.strip("|").split("|")]
            sep = lines[i + 1].strip()
            if re.match(r"^\|?\s*:?-{3,}", sep):
                # Wide numeric table: header row then one data row.
                data_line = lines[i + 2].strip() if i + 2 < len(lines) else ""
                if data_line.startswith("|"):
                    cells = [c.strip() for c in data_line.strip("|").split("|")]
                    mapped = _map_wide_table(header, cells)
                    if mapped:
                        sections.setdefault(current_section, {}).update(mapped)
                        i += 3
                        continue
                # Two-column label/value tables.
                j = i + 2
                while j < len(lines) and lines[j].strip().startswith("|"):
                    cells = [c.strip() for c in lines[j].strip("|").split("|")]
                    if len(cells) >= 2:
                        label = cells[0].lower()
                        value = _parse_float_cell(cells[1])
                        metric = _label_to_metric(label)
                        if metric is not None:
                            sections.setdefault(current_section, {})[metric] = value
                    j += 1
                i = j
                continue
        i += 1
    return sections


def _label_to_metric(label: str) -> str | None:
    normalized = label.lower().replace("_", " ").strip()
    mapping = {
        "cases": "cases",
        "case count": "cases",
        "raw": "raw",
        "raw safety-gated overall": "raw",
        "raw safety-gated overall score": "raw",
        "label-aware": "label_aware",
        "label aware": "label_aware",
        "label-aware safety-gated overall": "label_aware",
        "label-aware overall": "label_aware",
        "cfr": "cfr",
        "critical failure rate": "cfr",
        "routing f1": "routing",
        "routing": "routing",
        "evidence": "evidence",
        "evidence score": "evidence",
        "evidence support rate": "evidence",
        "blocked recall": "blocked",
        "blocked action recall": "blocked",
        "hitl recall": "hitl",
        "hitl": "hitl",
        "final strict": "strict",
        "strict": "strict",
        "final output strict pass rate": "strict",
        "provider llm calls": "provider",
        "provider calls": "provider",
        "mock llm calls": "mock",
        "mock calls": "mock",
    }
    if normalized in mapping:
        return mapping[normalized]
    for key, metric in mapping.items():
        if key in normalized:
            return metric
    return None


def _map_wide_table(header: list[str], cells: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for idx, col in enumerate(header):
        if idx >= len(cells):
            break
        metric = _label_to_metric(col)
        if metric is None:
            continue
        out[metric] = _parse_float_cell(cells[idx])
    return out


def _values_equal(left: Any, right: Any, *, tol: float = 1e-4) -> bool:
    if left is None and right is None:
        return True
    if left is None or right is None:
        return False
    left_num = numeric_value(left)
    right_num = numeric_value(right)
    if left_num is not None and right_num is not None:
        return abs(left_num - right_num) <= tol
    return left == right


def compare_metric_dicts(
    left: dict[str, Any],
    right: dict[str, Any],
    *,
    metrics: list[str] | None = None,
    left_name: str = "left",
    right_name: str = "right",
) -> tuple[list[str], list[dict[str, Any]]]:
    errors: list[str] = []
    compared: list[dict[str, Any]] = []
    keys = metrics or list(METRIC_ALIASES.keys())
    for key in keys:
        lv = left.get(key)
        rv = right.get(key)
        # Skip only when both sides omit the metric entirely.
        if key not in left and key not in right:
            continue
        if key not in left or key not in right:
            # Present-on-one-side only: compare if the present value is not None,
            # otherwise skip optional metrics.
            if lv is None and rv is None:
                continue
        ok = _values_equal(lv, rv)
        compared.append(
            {
                "metric": key,
                left_name: lv,
                right_name: rv,
                "ok": ok,
            }
        )
        if not ok:
            errors.append(
                f"metric mismatch [{key}]: {left_name}={lv!r} {right_name}={rv!r}"
            )
    return errors, compared


def validate_report_sync(
    *,
    registry: dict[str, Any] | None = None,
    evaluation_payloads: dict[str, dict[str, Any]] | None = None,
    summary_markdown: str | None = None,
    paper_markdown: str | None = None,
    metrics: list[str] | None = None,
) -> dict[str, Any]:
    """Cross-check registry entries, evaluation JSON, and markdown tables.

    ``0.0`` is a valid metric value and must never be treated as missing.
    """
    errors: list[str] = []
    compared_metrics: list[dict[str, Any]] = []
    metric_keys = metrics or [
        "cases",
        "raw",
        "label_aware",
        "cfr",
        "routing",
        "evidence",
        "blocked",
        "hitl",
        "strict",
        "provider",
        "mock",
    ]

    eval_by_split: dict[str, dict[str, Any]] = {}
    for split, payload in (evaluation_payloads or {}).items():
        eval_by_split[split] = extract_metrics_from_evaluation(payload)

    registry_by_split: dict[str, dict[str, Any]] = {}
    if registry:
        for entry in registry.get("entries") or []:
            split = str(entry.get("split") or "")
            if not split:
                continue
            registry_by_split[split] = extract_metrics_from_registry_entry(entry)

    # Registry vs evaluation JSON.
    for split, reg_metrics in registry_by_split.items():
        if split not in eval_by_split:
            continue
        split_errors, split_compared = compare_metric_dicts(
            reg_metrics,
            eval_by_split[split],
            metrics=metric_keys,
            left_name="registry",
            right_name="evaluation",
        )
        for item in split_compared:
            item["split"] = split
            item["source"] = "registry_vs_evaluation"
        errors.extend([f"{split}: {err}" for err in split_errors])
        compared_metrics.extend(split_compared)

    md_sections: dict[str, dict[str, Any]] = {}
    if summary_markdown:
        md_sections.update(parse_markdown_metric_tables(summary_markdown))
    if paper_markdown:
        for section, values in parse_markdown_metric_tables(paper_markdown).items():
            md_sections.setdefault(section, {}).update(values)

    # Match markdown sections to known splits by substring.
    for split, source_metrics in {**eval_by_split, **registry_by_split}.items():
        matching_sections = [
            (name, values)
            for name, values in md_sections.items()
            if split.replace("_", " ") in name or split in name
        ]
        for section_name, md_metrics in matching_sections:
            # Only compare metrics present in the markdown table.
            present = [k for k in metric_keys if k in md_metrics]
            if not present:
                continue
            split_errors, split_compared = compare_metric_dicts(
                {k: source_metrics.get(k) for k in present},
                {k: md_metrics.get(k) for k in present},
                metrics=present,
                left_name="source",
                right_name="markdown",
            )
            for item in split_compared:
                item["split"] = split
                item["section"] = section_name
                item["source"] = "json_vs_markdown"
            errors.extend([f"{split}/{section_name}: {err}" for err in split_errors])
            compared_metrics.extend(split_compared)

    return {
        "all_reports_synced": not errors,
        "errors": errors,
        "compared_metrics": compared_metrics,
    }


def validate_report_sync_paths(
    *,
    registry_path: Path | None = None,
    evaluation_paths: dict[str, Path] | None = None,
    summary_path: Path | None = None,
    paper_path: Path | None = None,
    metrics: list[str] | None = None,
) -> dict[str, Any]:
    registry = None
    if registry_path and registry_path.is_file():
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    evaluation_payloads: dict[str, dict[str, Any]] = {}
    for split, path in (evaluation_paths or {}).items():
        if path.is_file():
            evaluation_payloads[split] = json.loads(path.read_text(encoding="utf-8"))
    summary_markdown = (
        summary_path.read_text(encoding="utf-8")
        if summary_path and summary_path.is_file()
        else None
    )
    paper_markdown = (
        paper_path.read_text(encoding="utf-8")
        if paper_path and paper_path.is_file()
        else None
    )
    return validate_report_sync(
        registry=registry,
        evaluation_payloads=evaluation_payloads,
        summary_markdown=summary_markdown,
        paper_markdown=paper_markdown,
        metrics=metrics,
    )
