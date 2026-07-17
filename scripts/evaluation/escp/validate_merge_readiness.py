from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from _bootstrap import ROOT

from fire_agent_demo.evaluation.escp.readiness import (
    build_current_readiness,
    readiness_markdown,
    validate_merge_evidence,
)


def _path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", default="outputs/escp_integration/testing/junit.xml")
    parser.add_argument("--manifest", default="outputs/escp_integration/manifests/development_manifest.json")
    parser.add_argument("--lineage", default="configs/escp/integration_lineage_v1.json")
    parser.add_argument("--smoke", default="outputs/escp_integration/evaluation/causal_ablation_smoke.json")
    parser.add_argument("--module-robustness", default="outputs/escp_integration/evaluation/robustness_module_level.json")
    parser.add_argument("--differential-robustness", default="outputs/escp_integration/evaluation/robustness_clean_attack_differential.json")
    parser.add_argument("--split-root", default="outputs/escp_integration/evaluation")
    parser.add_argument("--provider", default="outputs/escp_integration/evaluation/dense_reranker_validation.json")
    parser.add_argument("--base-branch", default="origin/develop")
    parser.add_argument("--job-results-json", default=os.environ.get("GITHUB_NEEDS_JSON"))
    parser.add_argument("--require-remote-jobs", action="store_true")
    parser.add_argument("--output", default="outputs/escp_integration/audit/current_readiness.json")
    parser.add_argument("--markdown-output", default="outputs/escp_integration/audit/current_readiness.md")
    args = parser.parse_args()
    job_results = json.loads(args.job_results_json) if args.job_results_json else None
    paths = {
        "junit_path": _path(args.junit),
        "manifest_path": _path(args.manifest),
        "lineage_path": _path(args.lineage),
        "smoke_path": _path(args.smoke),
        "module_robustness_path": _path(args.module_robustness),
        "differential_robustness_path": _path(args.differential_robustness),
    }
    errors = validate_merge_evidence(
        root=ROOT,
        **paths,
        job_results=job_results,
        require_remote_jobs=args.require_remote_jobs,
    )
    in_ci = os.environ.get("GITHUB_ACTIONS") == "true"
    status = (
        "blocked"
        if errors
        else ("ready_for_development_merge" if in_ci and args.require_remote_jobs else "conditional")
    )
    payload = build_current_readiness(
        root=ROOT,
        base_branch=args.base_branch,
        junit_path=paths["junit_path"],
        manifest_path=paths["manifest_path"],
        smoke_path=paths["smoke_path"],
        module_robustness_path=paths["module_robustness_path"],
        differential_robustness_path=paths["differential_robustness_path"],
        split_root=_path(args.split_root),
        provider_path=_path(args.provider),
        remote_ci_status=(
            "running" if in_ci and not errors
            else "failed" if in_ci
            else "not_executed"
        ),
        validation_errors=errors,
        merge_status=status,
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
