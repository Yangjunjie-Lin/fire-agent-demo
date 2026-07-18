"""Capability-aware split reporting and metric aggregation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.gold_adapter import adapt_gold


def load_cases(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def build_split_capability_report(cases: list[dict[str, Any]], *, split: str | None = None) -> dict[str, Any]:
    adapted = [adapt_gold(case) for case in cases]

    def available(field: str) -> int:
        return sum(bool(item["field_availability"].get(field)) for item in adapted)

    def nonempty(field: str) -> int:
        return sum(bool(item.get(field)) and bool(item["field_availability"].get(field)) for item in adapted)

    statuses: dict[str, dict[str, int]] = {}
    for item in adapted:
        for field, status in item["field_status"].items():
            statuses.setdefault(field, {})[status] = statuses.setdefault(field, {}).get(status, 0) + 1
    expert_count = sum(
        bool(
            (case.get("annotation") or {}).get("expert_annotated")
            or "expert" in str((case.get("annotation") or {}).get("label_source") or "").lower()
        )
        for case in cases
    )
    return {
        "schema_version": "escp-split-capability-v1",
        "split": split or (str(cases[0].get("split")) if cases else "unknown"),
        "case_count": len(cases),
        "mandatory_action_gold_count": nonempty("mandatory_action_ids"),
        "mandatory_action_applicable_case_count": available("mandatory_action_ids"),
        "evidence_topic_gold_count": nonempty("required_evidence_topics"),
        "evidence_topic_applicable_case_count": available("required_evidence_topics"),
        "hitl_gold_count": available("hitl_required"),
        "ordering_gold_count": nonempty("ordering_constraints"),
        "ordering_applicable_case_count": available("ordering_constraints"),
        "expert_annotated_count": expert_count,
        "single_curator_annotation_count": sum(int((case.get("annotation") or {}).get("annotator_count") or 0) == 1 for case in cases),
        "field_status_counts": statuses,
        "paper_eligible": False,
        "real_world_execution_allowed": False,
    }


def aggregate_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    metric_names = sorted({
        name for row in rows for name, value in (row.get("metrics") or {}).items()
        if isinstance(value, dict) and "value" in value
    })
    metrics: dict[str, Any] = {}
    for name in metric_names:
        entries = [(row.get("metrics") or {}).get(name) or {} for row in rows]
        values = [float(item["value"]) for item in entries if item.get("value") is not None]
        reasons: dict[str, int] = {}
        for item in entries:
            if item.get("value") is None:
                reason = str(item.get("na_reason") or "unspecified")
                reasons[reason] = reasons.get(reason, 0) + 1
        metrics[name] = {
            "mean": round(sum(values) / len(values), 6) if values else None,
            "applicable_count": len(values),
            "na_count": len(entries) - len(values),
            "na_reasons": reasons,
        }
    return metrics


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


__all__ = [
    "aggregate_metrics", "build_split_capability_report", "file_sha256", "load_cases",
]
