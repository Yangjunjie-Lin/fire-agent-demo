from __future__ import annotations

import argparse
import json
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from _bootstrap import ROOT

from fire_agent_demo.shared.config import config_fingerprint, load_runtime_config
from fire_agent_demo.control_planes.evaluation.escp.case_metrics import evaluate_case_metrics
from fire_agent_demo.control_planes.evaluation.escp.split_metrics import (
    aggregate_metrics,
    build_split_capability_report,
    file_sha256,
    load_cases,
)
from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline
from fire_agent_demo.shared.resources.loader import load_resource_bundle


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--split",
        choices=("all", "dev", "seed_curated", "challenge"),
        default="all",
    )
    parser.add_argument("--cases")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--output")
    parser.add_argument("--capability-output", default="outputs/escp_integration/evaluation/split_capability_report.json")
    args = parser.parse_args()
    if args.split == "all" and (args.cases or args.output):
        parser.error("--cases and --output require one explicit --split")
    splits = (
        ("dev", "seed_curated", "challenge")
        if args.split == "all"
        else (args.split,)
    )
    bundle = load_resource_bundle("configs/resources/default_v1.yaml")
    runtime = load_runtime_config()
    runtime = replace(runtime, retrieval=replace(runtime.retrieval, dense_provider="mock", reranker_provider="mock", provider_seed=20260717))
    capability_path = ROOT / args.capability_output
    capabilities = {}
    if capability_path.is_file():
        current = json.loads(capability_path.read_text(encoding="utf-8"))
        capabilities = current.get("splits", {}) if isinstance(current, dict) else {}
    any_failures = False

    for split in splits:
        cases_path = ROOT / (
            args.cases
            or f"benchmarks/fireagent_bench_v1/cases/{split}.jsonl"
        )
        cases = load_cases(cases_path)
        if args.limit:
            cases = cases[: args.limit]
        capability = build_split_capability_report(cases, split=split)
        rows = []
        failures = []
        for case in cases:
            started = time.perf_counter()
            try:
                snapshots = case.get("dynamic_snapshots") or []
                payload = run_full_pipeline(
                    str((case.get("input") or {}).get("scenario") or ""),
                    resource_bundle=bundle,
                    runtime_config=runtime,
                    tool_dynamic_state=(snapshots[-1] if snapshots else None),
                )
                metrics = evaluate_case_metrics(payload, case)
                rows.append({
                    "case_id": case.get("case_id"),
                    "metrics": metrics,
                    "plan_valid": bool((payload.get("escp_result") or {}).get("verification_result", {}).get("plan_valid")),
                    "risk_level": (payload.get("risk_assessment") or {}).get("risk_level"),
                    "final_response_allowed": bool((payload.get("deterministic_final_response") or {}).get("final_response_allowed")),
                    "runtime_seconds": round(time.perf_counter() - started, 6),
                })
            except Exception as exc:
                failures.append({
                    "case_id": case.get("case_id"),
                    "failure_type": type(exc).__name__,
                    "failure_message": str(exc),
                })
        output = {
            "schema_version": "escp-split-metrics-v1",
            "split": split,
            "case_count": len(cases),
            "completed_count": len(rows),
            "failed_count": len(failures),
            "run_status": "complete" if len(rows) == len(cases) and not failures else "incomplete_with_failures",
            "benchmark_path": str(cases_path.relative_to(ROOT)).replace("\\", "/"),
            "benchmark_sha256": file_sha256(cases_path),
            "resource_fingerprint": bundle.manifest["resource_bundle_sha256"],
            "config_fingerprint": config_fingerprint(runtime),
            "capability": capability,
            "metric_summary": aggregate_metrics(rows),
            "plan_validity": round(sum(item["plan_valid"] for item in rows) / len(rows), 6) if rows else None,
            "rows": rows,
            "failures": failures,
            "provider_status": {"dense": "mock", "reranker": "mock", "paid_api_calls": 0},
            "paper_eligible": False,
            "real_world_execution_allowed": False,
        }
        output_path = ROOT / (
            args.output
            or f"outputs/escp_integration/evaluation/{split}_metrics.json"
        )
        _write(output_path, output)
        capabilities[split] = capability
        any_failures = any_failures or bool(failures)
        print(json.dumps({
            "split": split,
            "completed": len(rows),
            "failed": len(failures),
            "output": str(output_path),
        }, indent=2))

    _write(capability_path, {
        "schema_version": "escp-split-capability-report-v1",
        "splits": capabilities,
        "formal_eligibility": False,
    })
    return 1 if any_failures else 0


raise SystemExit(main())
