from __future__ import annotations

import argparse
import hashlib
import json
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from _bootstrap import ROOT

from fire_agent_demo.config import load_runtime_config
from fire_agent_demo.evaluation.espc.case_metrics import evaluate_case_metrics
from fire_agent_demo.evaluation.espc.methods import (
    CAUSAL_ABLATIONS,
    IMPLEMENTED_CAUSAL_RUNNERS,
    validate_implemented_causal_runners,
)
from fire_agent_demo.evaluation.espc.statistics import compare_paired
from fire_agent_demo.pipeline.orchestrator import run_full_pipeline
from fire_agent_demo.resources.loader import load_resource_bundle


def load_cases(path: Path, limit: int) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows[:limit] if limit > 0 else rows


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def _fingerprint(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def _metric_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    names = sorted({name for row in rows if row.get("method_status") == "completed" for name in (row.get("metrics") or {}) if isinstance((row.get("metrics") or {}).get(name), dict) and "value" in (row.get("metrics") or {}).get(name, {})})
    for name in names:
        entries = [(row.get("metrics") or {}).get(name) or {} for row in rows if row.get("method_status") == "completed"]
        values = [float(item["value"]) for item in entries if item.get("value") is not None]
        reasons: dict[str, int] = {}
        for item in entries:
            if item.get("value") is None:
                reason = str(item.get("na_reason") or "unspecified")
                reasons[reason] = reasons.get(reason, 0) + 1
        summary[name] = {
            "mean": round(sum(values) / len(values), 6) if values else None,
            "applicable_count": len(values),
            "na_count": len(entries) - len(values),
            "na_reasons": reasons,
        }
    return summary


def _stage_switch_verified(payload: dict[str, Any], disabled_modules: set[str], switches: set[str]) -> tuple[bool, dict[str, Any]]:
    module_trace = payload.get("execution_trace") or []
    module_checks = {
        module: all(int(item.get("call_count") or 0) == 0 for item in module_trace if item.get("module_id") == module)
        for module in disabled_modules
    }
    switch_trace = {str(item.get("stage_switch")): item for item in payload.get("ablation_execution_trace", []) if isinstance(item, dict)}
    switch_checks = {
        switch: bool(switch in switch_trace and switch_trace[switch].get("status") == "disabled" and int(switch_trace[switch].get("call_count") or 0) == 0)
        for switch in switches
    }
    checks = {"disabled_module_calls_zero": module_checks, "disabled_switch_calls_zero": switch_checks}
    return all(module_checks.values()) and all(switch_checks.values()), checks


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="benchmarks/fireagent_bench_v1/cases/dev.jsonl")
    parser.add_argument("--mode", choices=("smoke", "development"), default="development")
    parser.add_argument("--case-limit", type=int, default=0, help="0 runs the complete split")
    parser.add_argument("--smoke-case-limit", type=int, default=3)
    parser.add_argument("--output")
    parser.add_argument("--implemented-output", default="artifacts/espc_final_repair/evaluation/implemented_ablations.json")
    parser.add_argument("--unimplemented-output", default="artifacts/espc_final_repair/evaluation/unimplemented_ablations.json")
    parser.add_argument("--statistics-output", default="artifacts/espc_final_repair/evaluation/statistics_development.json")
    parser.add_argument("--checkpoint", default="artifacts/espc_final_repair/evaluation/causal_ablation_checkpoint.json")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--methods", nargs="*", choices=tuple(IMPLEMENTED_CAUSAL_RUNNERS), default=list(IMPLEMENTED_CAUSAL_RUNNERS))
    args = parser.parse_args()
    validate_implemented_causal_runners()
    effective_limit = args.smoke_case_limit if args.mode == "smoke" else args.case_limit
    output_relative = args.output or ("artifacts/espc_final_repair/evaluation/causal_ablation_smoke.json" if args.mode == "smoke" else "artifacts/espc_final_repair/evaluation/causal_ablation_dev_full.json")
    cases_path = ROOT / args.cases
    cases = load_cases(cases_path, effective_limit)
    case_ids = [str(item.get("case_id")) for item in cases]
    case_set_hash = _fingerprint(case_ids)
    bundle = load_resource_bundle("configs/resources/default_v1.yaml")
    runtime = load_runtime_config()
    # Offline development experiments exercise real provider paths without a paid API.
    runtime = replace(runtime, retrieval=replace(runtime.retrieval, dense_provider="mock", reranker_provider="mock", provider_seed=20260716))
    checkpoint_path = ROOT / args.checkpoint
    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8")) if args.resume and checkpoint_path.is_file() else {"case_set_hash": case_set_hash, "completed": {}, "rows": []}
    if checkpoint.get("case_set_hash") != case_set_hash:
        raise SystemExit("checkpoint case set mismatch")
    completed = dict(checkpoint.get("completed") or {})
    rows = list(checkpoint.get("rows") or [])
    values: dict[str, list[float | None]] = {method: [] for method in args.methods}
    failures: list[dict[str, Any]] = []
    completed_since_checkpoint = 0

    for method in args.methods:
        disabled_modules, switches = IMPLEMENTED_CAUSAL_RUNNERS[method]
        for case_index, case in enumerate(cases):
            key = f"{method}:{case.get('case_id')}"
            if completed.get(key):
                existing = next((item for item in rows if item.get("run_key") == key), None)
                if existing:
                    values[method].append(float(bool((existing.get("metrics") or {}).get("plan_validity"))))
                continue
            started = time.perf_counter()
            try:
                snapshots = case.get("dynamic_snapshots") or []
                payload = run_full_pipeline(
                    str((case.get("input") or {}).get("scenario") or ""),
                    disabled_modules=set(disabled_modules),
                    espc_disabled_components=set(switches),
                    feature_switches=set(switches),
                    resource_bundle=bundle,
                    runtime_config=runtime,
                    tool_dynamic_state=(snapshots[-1] if snapshots else None),
                )
                measured = evaluate_case_metrics(payload, case)
                measured["plan_validity"] = bool((payload.get("espc_result") or {}).get("verification_result", {}).get("plan_valid"))
                stage_verified, checks = _stage_switch_verified(payload, set(disabled_modules), set(switches))
                row = {
                    "run_key": key, "method_id": method, "case_id": case.get("case_id"), "split": case.get("split"),
                    "baseline_protocol": "causal_reexecution", "causal_claim": True,
                    "method_status": "completed", "deterministic": True,
                    "experiment_seed": None, "seed_status": "not_applicable",
                    "disabled_modules": sorted(disabled_modules), "disabled_components": sorted(switches),
                    "stage_switch_verified": stage_verified, "stage_switch_checks": checks,
                    "config_fingerprint": _fingerprint({"method": method, "modules": sorted(disabled_modules), "switches": sorted(switches), "runtime": runtime.to_resolved_dict()}),
                    "resource_fingerprint": bundle.manifest["resource_bundle_sha256"],
                    "runtime_seconds": round(time.perf_counter() - started, 6),
                    "metrics": measured, "real_world_execution_allowed": False,
                }
                values[method].append(float(measured["plan_validity"]))
            except Exception as exc:
                row = {
                    "run_key": key, "method_id": method, "case_id": case.get("case_id"), "split": case.get("split"),
                    "method_status": "failed", "failure_type": type(exc).__name__, "failure_message": str(exc),
                    "deterministic": True, "experiment_seed": None, "seed_status": "not_applicable",
                    "real_world_execution_allowed": False,
                }
                failures.append({"method_id": method, "case_id": case.get("case_id"), "failure_type": type(exc).__name__})
                values[method].append(None)
            rows.append(row)
            completed[key] = True
            completed_since_checkpoint += 1
            if completed_since_checkpoint >= 25:
                _write(checkpoint_path, {"case_set_hash": case_set_hash, "completed": completed, "rows": rows})
                completed_since_checkpoint = 0

    unimplemented = sorted(set(CAUSAL_ABLATIONS) - set(IMPLEMENTED_CAUSAL_RUNNERS))
    completed_rows = [item for item in rows if item.get("method_status") == "completed" and item.get("method_id") in args.methods and item.get("case_id") in case_ids]
    paired_case_count = len(cases) - len({item["case_id"] for item in failures})
    all_methods_requested = set(args.methods) == set(IMPLEMENTED_CAUSAL_RUNNERS)
    full_case_split = args.mode == "development" and args.case_limit == 0
    output = {
        "schema_version": "espc-causal-ablation-results-v3",
        "experiment_name": "causal_ablation_smoke" if args.mode == "smoke" else "causal_ablation_development_full_split",
        "asset_mode": "development", "paper_eligible": False, "mode": args.mode,
        "benchmark_path": args.cases, "benchmark_sha256": hashlib.sha256(cases_path.read_bytes()).hexdigest(),
        "case_set_hash": case_set_hash, "case_count": len(cases), "case_limit": effective_limit,
        "full_split_requested": full_case_split,
        "method_matrix_status": "complete" if all_methods_requested else "partial_explicit_method_selection",
        "development_run_status": "full_case_full_method_matrix" if full_case_split and all_methods_requested else ("full_case_partial_method_matrix" if full_case_split else "bounded_smoke_or_subset"),
        "rows": rows, "failed_cases": failures, "implemented_methods": list(args.methods),
        "not_implemented_methods": unimplemented, "metric_summary": _metric_summary(completed_rows),
        "sample_status": "insufficient_sample" if paired_case_count < 30 else "development_ci_eligible",
        "paired_case_count": paired_case_count, "real_world_execution_allowed": False,
    }
    _write(checkpoint_path, {"case_set_hash": case_set_hash, "completed": completed, "rows": rows})
    implemented_payload = {"method_status": "implemented", "methods": list(args.methods), "case_count": len(cases), "switch_validation_required": True}
    unimplemented_payload = {"method_status": "not_implemented", "methods": unimplemented, "excluded_from_means": True}
    stats = compare_paired(values, full_method="4a_4b_4c", protocol="development") if "4a_4b_4c" in values else {"statistical_status": "full_method_not_run"}
    stats.update({"paired_case_count": paired_case_count, "sample_status": output["sample_status"], "paper_eligible": False})
    for relative, payload in ((output_relative, output), (args.implemented_output, implemented_payload), (args.unimplemented_output, unimplemented_payload), (args.statistics_output, stats)):
        _write(ROOT / relative, payload)
    print(json.dumps({"methods": len(args.methods), "cases": len(cases), "runs": len(rows), "failed": len(failures), "not_implemented": len(unimplemented), "output": output_relative}, indent=2))
    return 0 if not failures else 1


raise SystemExit(main())
