from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .base import TrackSpec
from .metrics_common import format_metric


def build_track_report(
    track: TrackSpec,
    metrics: Mapping[str, Any] | None = None,
    benefit: Mapping[str, Any] | None = None,
) -> str:
    metric_payload = dict(metrics or {})
    benefit_payload = dict(benefit or {})
    lines = [
        f"# Module Track: `{track.module_id}`",
        "",
        f"## Problem",
        "",
        track.problem,
        "",
        "## Applicability And Gold Source",
        "",
        f"- Applicable cases: {track.applicable_cases}",
        f"- Gold source: {track.gold_source}",
        "",
        "## Inputs",
        "",
        *_bullets(track.inputs),
        "",
        "## Outputs",
        "",
        *_bullets(track.outputs),
        "",
        "## Functional Metrics",
        "",
        *_bullets(track.functional_metrics),
        "",
        "## Safety Metrics",
        "",
        *_bullets(track.safety_metrics),
        "",
        "## Efficiency Metrics",
        "",
        *_bullets(track.efficiency_metrics),
        "",
        "## Downstream Contribution",
        "",
        track.downstream_contribution,
        "",
    ]
    if metric_payload:
        lines.extend(["## Current Metric Snapshot", "", *_metric_lines(metric_payload), ""])
    if benefit_payload:
        lines.extend(["## Benefit Vector", "", *_benefit_lines(benefit_payload), ""])
    lines.extend(
        [
            "## Failure Modes",
            "",
            *_bullets(track.failure_modes),
            "",
            "## Limitations",
            "",
            *_bullets(track.limitations),
            "",
        ]
    )
    return "\n".join(lines)


def build_module_level_report(
    tracks: Sequence[TrackSpec],
    *,
    metrics_by_module: Mapping[str, Mapping[str, Any]] | None = None,
    benefits_by_module: Mapping[str, Mapping[str, Any]] | None = None,
    evidence_paths: Sequence[str] = (),
) -> str:
    metrics_by_module = metrics_by_module or {}
    benefits_by_module = benefits_by_module or {}
    lines = [
        "# Module-Level Evaluation Tracks",
        "",
        "This document defines specialized module-level tracks for FireAgent-Bench. "
        "The tracks are diagnostic contracts unless a module is evaluated through "
        "a completed causal re-execution with the target module disabled.",
        "",
        "Gold labels must not be changed to improve scores. Paid APIs are not required "
        "to build these reports; existing offline seed_curated artifacts are used when present.",
        "",
        "## Protocol Notes",
        "",
        "- `diagnostic_trace_intervention` edits or inspects completed traces and must not be reported as a causal contribution estimate.",
        "- `causal_reexecution` independently re-runs the pipeline with a module disabled and must prove the disabled module's `call_count=0` before claiming causal contribution.",
        "- Empty-denominator metrics are reported as `N/A`, never as `1.0`.",
        "- Ablation deltas near zero are reported as limited measured contribution.",
        "",
    ]
    if evidence_paths:
        lines.extend(["## Evidence Paths", "", *_bullets(evidence_paths), ""])
    for track in tracks:
        lines.extend(
            [
                f"## `{track.module_id}`",
                "",
                f"Problem: {track.problem}",
                "",
                f"Applicable cases: {track.applicable_cases}",
                "",
                f"Gold source: {track.gold_source}",
                "",
                "Inputs:",
                *_bullets(track.inputs),
                "",
                "Outputs:",
                *_bullets(track.outputs),
                "",
                "Functional metrics:",
                *_bullets(track.functional_metrics),
                "",
                "Safety metrics:",
                *_bullets(track.safety_metrics),
                "",
                "Efficiency metrics:",
                *_bullets(track.efficiency_metrics),
                "",
                f"Downstream contribution: {track.downstream_contribution}",
                "",
                "Failure modes:",
                *_bullets(track.failure_modes),
                "",
                "Limitations:",
                *_bullets(track.limitations),
                "",
            ]
        )
        benefit = dict(benefits_by_module.get(track.module_id, {}))
        if benefit:
            lines.extend([*_benefit_lines(benefit), ""])
    return "\n".join(lines)


def _bullets(items: Sequence[str]) -> list[str]:
    return [f"- {item}" for item in items]


def _metric_lines(metrics: Mapping[str, Any]) -> list[str]:
    lines: list[str] = []
    for name, payload in sorted(metrics.items()):
        if isinstance(payload, dict) and {"status", "value"} <= set(payload):
            value = format_metric(payload)
            denominator = payload.get("denominator", 0)
            applicable = payload.get("applicable_case_count", 0)
            lines.append(
                f"- `{name}`: {value} (denominator={denominator}, applicable_case_count={applicable}, status={payload.get('status')})"
            )
        else:
            lines.append(f"- `{name}`: {payload}")
    return lines


def _benefit_lines(benefit: Mapping[str, Any]) -> list[str]:
    lines = [
        f"- Protocol: `{benefit.get('comparison_protocol', 'unknown')}`",
        f"- Status: `{benefit.get('status', 'unknown')}`",
        f"- Causal re-execution valid: {bool(benefit.get('causal_reexecution_valid'))}",
        f"- Primary delta: {float(benefit.get('primary_delta') or 0.0):.4f}",
        f"- Interpretation: {benefit.get('interpretation', '')}",
    ]
    metric_deltas = benefit.get("metric_deltas")
    if isinstance(metric_deltas, dict) and metric_deltas:
        lines.append("- Metric deltas:")
        for name, payload in sorted(metric_deltas.items()):
            if not isinstance(payload, dict):
                continue
            lines.append(
                f"  - `{name}`: full={float(payload.get('full') or 0.0):.4f}, without={float(payload.get('without_module') or 0.0):.4f}, delta={float(payload.get('delta') or 0.0):.4f}"
            )
    return lines
