from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from _bootstrap import ROOT

from fire_agent_demo.control_planes.evaluation.escp.readiness import (
    build_current_readiness,
    collect_readiness_warnings,
    readiness_markdown,
    resolve_readiness_status,
    resolve_remote_ci_status,
    validate_merge_evidence,
)


def _path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", default="outputs/escp_integration/testing/junit.xml")
    parser.add_argument("--summary", default="outputs/escp_integration/testing/test_summary.json")
    parser.add_argument("--manifest", default="outputs/escp_integration/manifests/development_manifest.json")
    parser.add_argument("--lineage", default="configs/escp/integration_lineage_v1.json")
    parser.add_argument("--smoke", default="outputs/escp_integration/evaluation/causal_ablation_smoke.json")
    parser.add_argument("--module-robustness", default="outputs/escp_integration/evaluation/robustness_module_level.json")
    parser.add_argument("--differential-robustness", default="outputs/escp_integration/evaluation/robustness_clean_attack_differential.json")
    parser.add_argument("--split-root", default="outputs/escp_integration/evaluation")
    parser.add_argument("--provider", default="outputs/escp_integration/evaluation/dense_reranker_validation.json")
    parser.add_argument("--legacy", default="outputs/escp_integration/audit/legacy_reference_report.json")
    parser.add_argument("--base-branch", default="origin/develop")
    parser.add_argument("--job-results-json", default=os.environ.get("GITHUB_NEEDS_JSON"))
    parser.add_argument("--require-remote-jobs", action="store_true")
    parser.add_argument("--output", default="outputs/escp_integration/audit/current_readiness.json")
    parser.add_argument("--markdown-output", default="outputs/escp_integration/audit/current_readiness.md")
    args = parser.parse_args()
    try:
        job_results = json.loads(args.job_results_json) if args.job_results_json else None
    except json.JSONDecodeError:
        job_results = None
    paths = {
        "junit_path": _path(args.junit),
        "summary_path": _path(args.summary),
        "manifest_path": _path(args.manifest),
        "lineage_path": _path(args.lineage),
        "smoke_path": _path(args.smoke),
        "module_robustness_path": _path(args.module_robustness),
        "differential_robustness_path": _path(args.differential_robustness),
        "split_root": _path(args.split_root),
        "provider_path": _path(args.provider),
        "legacy_path": _path(args.legacy),
    }
    errors = validate_merge_evidence(
        root=ROOT,
        **paths,
        job_results=job_results,
        require_remote_jobs=args.require_remote_jobs,
    )
    in_ci = os.environ.get("GITHUB_ACTIONS") == "true"
    status = resolve_readiness_status(
        in_ci=in_ci,
        require_remote_jobs=args.require_remote_jobs,
        errors=errors,
    )
    manifest_payload = {}
    differential_payload = {}
    try:
        manifest_payload = json.loads(paths["manifest_path"].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
    try:
        differential_payload = json.loads(
            paths["differential_robustness_path"].read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        pass
    warnings = collect_readiness_warnings(
        manifest=manifest_payload,
        differential=differential_payload,
        require_remote_jobs=args.require_remote_jobs,
    )
    payload = build_current_readiness(
        root=ROOT,
        base_branch=args.base_branch,
        junit_path=paths["junit_path"],
        manifest_path=paths["manifest_path"],
        smoke_path=paths["smoke_path"],
        module_robustness_path=paths["module_robustness_path"],
        differential_robustness_path=paths["differential_robustness_path"],
        split_root=paths["split_root"],
        provider_path=paths["provider_path"],
        legacy_path=paths["legacy_path"],
        remote_ci_status=resolve_remote_ci_status(
            in_ci=in_ci,
            require_remote_jobs=args.require_remote_jobs,
            errors=errors,
        ),
        blocking_errors=errors,
        warnings=warnings,
        merge_status=status,
        job_results=job_results,
    )
    output = _path(args.output)
    markdown_output = _path(args.markdown_output)
    output.parent.mkdir(parents=True, exist_ok=True)
    markdown_output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_output.write_text(readiness_markdown(payload), encoding="utf-8")
    print(json.dumps({"status": status, "errors": errors}, indent=2))
    return 1 if errors else 0


raise SystemExit(main())
