from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from _bootstrap import ROOT

from fire_agent_demo.evaluation.escp.manifest import build_manifest, validate_manifest_traceability


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--repository-state", choices=("clean", "dirty", "unknown"), required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--summary-output")
    parser.add_argument("--hash-output")
    parser.add_argument("--formal-output")
    parser.add_argument("--exit-code", type=int, default=0)
    parser.add_argument("--ci-run-id", default=os.environ.get("GITHUB_RUN_ID"))
    parser.add_argument("--ci-run-attempt", default=os.environ.get("GITHUB_RUN_ATTEMPT"))
    parser.add_argument("--workflow-name", default=os.environ.get("GITHUB_WORKFLOW"))
    parser.add_argument("--workflow-event", default=os.environ.get("GITHUB_EVENT_NAME"))
    parser.add_argument("--source-develop")
    parser.add_argument("--completion-source")
    parser.add_argument("--integration-head")
    args = parser.parse_args()
    junit = (ROOT / args.junit).resolve() if not Path(args.junit).is_absolute() else Path(args.junit)
    output = (ROOT / args.output).resolve() if not Path(args.output).is_absolute() else Path(args.output)
    summary_output = Path(args.summary_output) if args.summary_output else output.parents[1] / "testing/test_summary.json"
    hash_output = Path(args.hash_output) if args.hash_output else output.parents[1] / "testing/test_artifact.sha256"
    formal_output = Path(args.formal_output) if args.formal_output else output.with_name("formal_readiness_report.json")
    for name, value in (("summary", summary_output), ("hash", hash_output), ("formal", formal_output)):
        if not value.is_absolute():
            if name in {"summary", "hash"} and args.summary_output is None and args.hash_output is None:
                continue
            resolved = (ROOT / value).resolve()
            if name == "summary": summary_output = resolved
            elif name == "hash": hash_output = resolved
            else: formal_output = resolved
    manifest, summary, formal = build_manifest(
        root=ROOT,
        junit_path=junit,
        source_commit_sha=args.source_commit,
        repository_state=args.repository_state,
        test_exit_code=args.exit_code,
        ci_run_id=args.ci_run_id,
        ci_run_attempt=args.ci_run_attempt,
        workflow_name=args.workflow_name,
        workflow_event=args.workflow_event,
        artifact_generated_after_checkout=True,
        source_develop_sha=args.source_develop,
        completion_source_sha=args.completion_source,
        integration_head_sha=args.integration_head,
    )
    errors = validate_manifest_traceability(manifest, junit_path=junit)
    if errors:
        raise SystemExit("manifest traceability failed: " + ",".join(errors))
    _write(output, manifest)
    _write(summary_output, summary)
    _write(formal_output, formal)
    hash_output.parent.mkdir(parents=True, exist_ok=True)
    hash_output.write_text(f"{summary['artifact_sha256']}  {junit.name}\n", encoding="ascii")
    print(json.dumps({"source_commit_sha": manifest["source_commit_sha"], "generator_runtime_sha": manifest["generator_runtime_sha"], "junit_sha256": summary["artifact_sha256"], "tests_passed": manifest["tests_passed"]}, indent=2))
    return 0


raise SystemExit(main())
