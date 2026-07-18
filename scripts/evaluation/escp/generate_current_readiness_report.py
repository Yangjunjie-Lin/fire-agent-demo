from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from _bootstrap import ROOT

from fire_agent_demo.control_planes.evaluation.escp.readiness import (
    build_current_readiness,
    readiness_markdown,
)


def _path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-branch", default="origin/develop")
    parser.add_argument("--junit", default="outputs/escp_integration/testing/junit.xml")
    parser.add_argument(
        "--manifest",
        default="outputs/escp_integration/manifests/development_manifest.json",
    )
    parser.add_argument(
        "--smoke",
        default="outputs/escp_integration/evaluation/causal_ablation_smoke.json",
    )
    parser.add_argument(
        "--module-robustness",
        default="outputs/escp_integration/evaluation/robustness_module_level.json",
    )
    parser.add_argument(
        "--differential-robustness",
        default="outputs/escp_integration/evaluation/robustness_clean_attack_differential.json",
    )
    parser.add_argument(
        "--split-root",
        default="outputs/escp_integration/evaluation",
    )
    parser.add_argument(
        "--provider",
        default="outputs/escp_integration/evaluation/dense_reranker_validation.json",
    )
    parser.add_argument(
        "--legacy",
        default="outputs/escp_integration/audit/legacy_reference_report.json",
    )
    parser.add_argument("--job-results-json", default=os.environ.get("GITHUB_NEEDS_JSON"))
    parser.add_argument(
        "--remote-ci-status",
        choices=("running", "passed", "failed", "not_executed"),
        default=("running" if os.environ.get("GITHUB_ACTIONS") == "true" else "not_executed"),
    )
    parser.add_argument(
        "--merge-status",
        choices=("ready_for_development_merge", "blocked", "conditional"),
        default="conditional",
    )
    parser.add_argument("--validation-errors-json")
    parser.add_argument(
        "--output",
        default="outputs/escp_integration/audit/current_readiness.json",
    )
    parser.add_argument(
        "--markdown-output",
        default="outputs/escp_integration/audit/current_readiness.md",
    )
    args = parser.parse_args()
    errors = (
        json.loads(args.validation_errors_json)
        if args.validation_errors_json
        else []
    )
    try:
        job_results = (
            json.loads(args.job_results_json) if args.job_results_json else None
        )
    except json.JSONDecodeError:
        job_results = None
    payload = build_current_readiness(
        root=ROOT,
        base_branch=args.base_branch,
        junit_path=_path(args.junit),
        manifest_path=_path(args.manifest),
        smoke_path=_path(args.smoke),
        module_robustness_path=_path(args.module_robustness),
        differential_robustness_path=_path(args.differential_robustness),
        split_root=_path(args.split_root),
        provider_path=_path(args.provider),
        legacy_path=_path(args.legacy),
        remote_ci_status=args.remote_ci_status,
        blocking_errors=errors,
        warnings=[],
        merge_status=args.merge_status,
        job_results=job_results,
    )
    output = _path(args.output)
    markdown_output = _path(args.markdown_output)
    output.parent.mkdir(parents=True, exist_ok=True)
    markdown_output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    markdown_output.write_text(readiness_markdown(payload), encoding="utf-8")
    print(json.dumps({
        "merge_readiness": payload["merge_readiness"],
        "remote_ci_status": payload["remote_ci_status"],
        "output": str(output),
    }, indent=2))
    return 0


raise SystemExit(main())
