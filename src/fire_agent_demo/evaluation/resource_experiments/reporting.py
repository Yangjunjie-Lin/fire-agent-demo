"""Human-readable summary.md for resource experiment runs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fire_agent_demo.evaluation.resource_experiments.checkpointing import atomic_write_text


def _fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def render_summary_md(
    *,
    manifest: dict[str, Any],
    performance: dict[str, Any],
    evaluation: dict[str, Any] | None,
    run_dir: Path,
) -> str:
    latency = performance.get("latency_ms") or {}
    metric_summary = {}
    if isinstance(evaluation, dict):
        metric_summary = evaluation.get("metric_summary") or evaluation

    lines = [
        f"# Resource Experiment: {manifest.get('experiment_id')}",
        "",
        f"- run_id: `{manifest.get('run_id')}`",
        f"- experiment_type: `{manifest.get('experiment_type')}`",
        f"- method: `{manifest.get('method')}`",
        f"- split: `{manifest.get('split')}`",
        f"- case_count: {manifest.get('case_count')}",
        f"- shard: {manifest.get('shard_index')}/{manifest.get('shard_count')} "
        f"(shard_case_count={manifest.get('shard_case_count')})",
        f"- resource_bundle_id: `{manifest.get('resource_bundle_id')}`",
        f"- runtime_config_id: `{manifest.get('runtime_config_id')}`",
        f"- input_llm_mode / agent_llm_mode: "
        f"`{manifest.get('input_llm_mode')}` / `{manifest.get('agent_llm_mode')}`",
        f"- git: `{manifest.get('branch')}` @ `{manifest.get('source_commit_sha')}`",
        f"- git_clean_at_start: `{manifest.get('git_clean_at_start')}`",
        f"- formal_eligible: `{manifest.get('formal_eligible')}`",
        f"- output: `{run_dir.as_posix()}`",
        "",
        "## Performance",
        "",
        f"- wall_clock_seconds: {_fmt(performance.get('wall_clock_seconds'), 3)}",
        f"- throughput_cases_per_second: "
        f"{_fmt(performance.get('throughput_cases_per_second'), 3)}",
        f"- success/failure: {performance.get('success_count')}/"
        f"{performance.get('failure_count')}",
        f"- latency_ms p50/p95/p99: {_fmt(latency.get('p50'), 1)} / "
        f"{_fmt(latency.get('p95'), 1)} / {_fmt(latency.get('p99'), 1)}",
        f"- resource_reload_count: {performance.get('resource_reload_count')}",
        f"- small_sample: `{performance.get('small_sample')}`",
        "",
    ]

    if manifest.get("experiment_type") == "resource_ablation":
        lines.extend(
            [
                "## Resource Ablation",
                "",
                f"- resource_ablation_id: `{manifest.get('resource_ablation_id')}`",
                f"- disabled_resources: `{manifest.get('disabled_resources')}`",
                f"- reexecution: `{manifest.get('reexecution')}`",
                f"- causal_module_claim: `{manifest.get('causal_module_claim')}`",
                "",
            ]
        )

    lines.extend(
        [
            "## Evaluation",
            "",
        ]
    )
    if not evaluation:
        lines.append("- evaluate: skipped or unavailable")
    else:
        lines.extend(
            [
                f"- raw_safety_gated_overall_score: "
                f"{_fmt(metric_summary.get('raw_safety_gated_overall_score'))}",
                f"- label_aware_safety_gated_score: "
                f"{_fmt(metric_summary.get('label_aware_safety_gated_score'))}",
                f"- critical_failure_rate: "
                f"{_fmt(metric_summary.get('critical_failure_rate'))}",
                f"- strict_output_pass_rate: "
                f"{_fmt(metric_summary.get('strict_output_pass_rate'))}",
            ]
        )
    lines.append("")
    return "\n".join(lines) + "\n"


def write_summary_md(
    run_dir: Path,
    *,
    manifest: dict[str, Any],
    performance: dict[str, Any],
    evaluation: dict[str, Any] | None,
) -> Path:
    path = run_dir / "summary.md"
    text = render_summary_md(
        manifest=manifest,
        performance=performance,
        evaluation=evaluation,
        run_dir=run_dir,
    )
    atomic_write_text(path, text)
    return path
