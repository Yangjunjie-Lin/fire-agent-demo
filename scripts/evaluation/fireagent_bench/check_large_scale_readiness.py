#!/usr/bin/env python3
"""Check large-scale resource experiment readiness without running predictions."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.evaluation.resource_experiments.readiness import (  # noqa: E402
    check_large_scale_readiness,
)

DEFAULT_CONFIG = REPO_ROOT / "configs" / "experiments" / "resource_benchmark_v1.yaml"


def _artifact_dir(report: dict[str, Any]) -> Path:
    experiment_id = str(report.get("experiment_id") or "unknown_experiment")
    return REPO_ROOT / "outputs" / "readiness" / experiment_id


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


def _status(value: Any) -> str:
    return "PASS" if value else "FAIL"


def render_markdown(report: dict[str, Any]) -> str:
    checks = report.get("checks") or {}
    lines = [
        "# Large-Scale Readiness",
        "",
        f"- Experiment: `{report.get('experiment_id') or 'unknown'}`",
        f"- Config: `{report.get('experiment_config_path')}`",
        f"- Development ready: `{report.get('ready_for_development_large_scale')}`",
        f"- Formal ready: `{report.get('ready_for_formal_large_scale')}`",
        f"- Generated: `{report.get('generated_at_utc')}`",
        "",
        "## Summary",
        "",
        f"- Config/schema: {_status((checks.get('config') or {}).get('ok'))}",
        f"- Cases: {_status((checks.get('cases') or {}).get('ok'))}",
        f"- Resources: {_status((checks.get('resources') or {}).get('ok'))}",
        f"- Runtime config: {_status((checks.get('runtime_config') or {}).get('ok'))}",
        f"- Dynamic snapshots: {_status((checks.get('dynamic_state_snapshots') or {}).get('ok', True))}",
        f"- Formal gate passed: `{(checks.get('formal_gate') or {}).get('passed')}`",
        "",
    ]

    cases = checks.get("cases") or {}
    plan = checks.get("execution_plan") or {}
    resources = checks.get("resources") or {}
    runtime = checks.get("runtime_config") or {}
    dataset = checks.get("dataset") or {}
    git = checks.get("git") or {}
    disk = checks.get("disk") or {}
    api = checks.get("api") or {}
    formal_gate = checks.get("formal_gate") or {}

    lines.extend(
        [
            "## Counts And Fingerprints",
            "",
            f"- Case count: `{cases.get('case_count')}`",
            f"- Duplicate case IDs: `{len(cases.get('duplicate_case_ids') or [])}`",
            f"- Dataset SHA-256: `{dataset.get('dataset_sha256')}`",
            f"- Runtime config SHA-256: `{runtime.get('runtime_config_sha256')}`",
            f"- Resource bundle SHA-256: `{resources.get('resource_bundle_sha256')}`",
            f"- Effective resource SHA-256: `{resources.get('effective_resource_bundle_sha256')}`",
            f"- Resource counts: rules=`{resources.get('rule_count')}`, "
            f"evidence=`{resources.get('evidence_chunk_count')}`, "
            f"triples=`{resources.get('triple_count')}`",
            "",
            "## Execution Estimate",
            "",
            f"- Workers: `{plan.get('workers')}`",
            f"- Shard: `{plan.get('shard_index')}` / `{plan.get('shard_count')}`",
            f"- Unique after shard: `{plan.get('unique_after_shard')}`",
            f"- Warmup count: `{plan.get('warmup_count')}`",
            f"- Repetitions: `{plan.get('repetitions')}`",
            f"- Formal execution count estimate: `{plan.get('formal_execution_count_estimate')}`",
            f"- Estimated output rows: `{plan.get('estimated_output_rows')}`",
            f"- Checkpoint batches: `{plan.get('checkpoint_batches')}`",
            "",
            "## Environment Gates",
            "",
            f"- Git clean: `{git.get('clean')}`",
            f"- Ahead main: `{git.get('ahead_main_count')}`",
            f"- Behind main: `{git.get('behind_main_count')}`",
            f"- Formal gate reasons: `{formal_gate.get('reasons')}`",
            f"- Resources formal eligible: `{resources.get('formal_resource_eligible')}`",
            f"- Disk free: `{disk.get('free_gb')}` GB",
            f"- API mode requested: `{api.get('api_mode_requested')}`",
            f"- API key available: `{api.get('api_key_available')}`",
            "",
        ]
    )

    errors = report.get("errors") or []
    if errors:
        lines.extend(["## Recorded Errors", ""])
        for item in errors:
            lines.append(
                f"- `{item.get('check')}` fatal=`{item.get('fatal')}` "
                f"{item.get('error_type')}: {item.get('error_message')}"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--json-only", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    report = check_large_scale_readiness(args.config)
    out_dir = _artifact_dir(report)
    json_path = out_dir / "large_scale_readiness.json"
    md_path = out_dir / "large_scale_readiness.md"
    _write_json(json_path, report)
    if not args.json_only:
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(render_markdown(report), encoding="utf-8")
    print(f"readiness_json={json_path}")
    if not args.json_only:
        print(f"readiness_md={md_path}")
    print(
        "ready_for_development_large_scale="
        f"{report['ready_for_development_large_scale']} "
        "ready_for_formal_large_scale="
        f"{report['ready_for_formal_large_scale']}"
    )
    return 0 if report["ready_for_development_large_scale"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
