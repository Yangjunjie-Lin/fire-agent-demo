from __future__ import annotations

import argparse
import hashlib
import json
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from _bootstrap import ROOT

from fire_agent_demo.shared.config import load_runtime_config
from fire_agent_demo.control_planes.evaluation.escp.case_metrics import evaluate_case_metrics
from fire_agent_demo.control_planes.evaluation.escp.failure_analysis import build_failure_distribution, classify_plan_failure
from fire_agent_demo.control_planes.evaluation.escp.methods import (
    CAUSAL_ABLATIONS,
    IMPLEMENTED_CAUSAL_RUNNERS,
    validate_implemented_causal_runners,
)
from fire_agent_demo.control_planes.evaluation.escp.statistics import compare_paired
from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import retrieve_evidence
from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline
from fire_agent_demo.shared.resources.loader import load_resource_bundle


def load_cases(path: Path, limit: int) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows[:limit] if limit > 0 else rows


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _fingerprint(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def _method_index_fingerprints(
    *, bundle: Any, runtime: Any, disabled_modules: set[str], switches: set[str]
) -> dict[str, Any]:
    if "knowledge_evidence_layer" in disabled_modules:
        return {
            "knowledge_evidence_layer": {
                "status": "disabled_by_ablation",
                "fingerprint": _fingerprint({
                    "resource": bundle.manifest["resource_bundle_sha256"],
                    "disabled_module": "knowledge_evidence_layer",
                }),
            }
        }
    result = retrieve_evidence(
        {"raw_text": "electrical fire smoke evacuation route conflict"},
        chunks=list(bundle.evidence_chunks),
        triples=list(bundle.kg_triples),
        retrieval_config=runtime.retrieval,
        feature_switches=switches,
        top_k=5,
    )
    return dict(result.get("index_fingerprints") or {})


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
    parser.add_argument("--implemented-output", default="outputs/escp_integration/evaluation/implemented_ablations.json")
    parser.add_argument("--unimplemented-output", default="outputs/escp_integration/evaluation/unimplemented_ablations.json")
    parser.add_argument("--statistics-output", default="outputs/escp_integration/evaluation/statistics_development.json")
    parser.add_argument("--failures-output", default="outputs/escp_integration/evaluation/failures.json")
    parser.add_argument("--failure-distribution-output", default="outputs/escp_integration/evaluation/failure_distribution.json")
    parser.add_argument("--switch-report-output", default="outputs/escp_integration/evaluation/switch_reality_report.json")
    parser.add_argument("--checkpoint", default="outputs/escp_integration/evaluation/causal_ablation_checkpoint.json")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--methods", nargs="*", choices=tuple(IMPLEMENTED_CAUSAL_RUNNERS), default=list(IMPLEMENTED_CAUSAL_RUNNERS))
    args = parser.parse_args()
    validate_implemented_causal_runners()
    effective_limit = args.smoke_case_limit if args.mode == "smoke" else args.case_limit
    output_relative = args.output or ("outputs/escp_integration/evaluation/causal_ablation_smoke.json" if args.mode == "smoke" else "outputs/escp_integration/evaluation/causal_ablation_dev_42x300.json")
    cases_path = ROOT / args.cases
    cases = load_cases(cases_path, effective_limit)
    case_ids = [str(item.get("case_id")) for item in cases]
    case_set_hash = _fingerprint(case_ids)
    method_set_hash = _fingerprint(sorted(args.methods))
    bundle = load_resource_bundle("configs/resources/default_v1.yaml")
    runtime = load_runtime_config()
    # Offline development experiments exercise real provider paths without a paid API.
    runtime = replace(runtime, retrieval=replace(runtime.retrieval, dense_provider="mock", reranker_provider="mock", provider_seed=20260716))
    checkpoint_path = ROOT / args.checkpoint
    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8")) if args.resume and checkpoint_path.is_file() else {"case_set_hash": case_set_hash, "method_set_hash": method_set_hash, "completed": {}, "rows": []}
    if checkpoint.get("case_set_hash") != case_set_hash or checkpoint.get("method_set_hash") != method_set_hash:
        raise SystemExit("checkpoint case or method set mismatch")
    completed = dict(checkpoint.get("completed") or {})
    rows = list(checkpoint.get("rows") or [])
    rows_by_key = {
        str(item.get("run_key")): item for item in rows if item.get("run_key")
    }
    index_fingerprints_by_method = {
        method: _method_index_fingerprints(
            bundle=bundle,
            runtime=runtime,
            disabled_modules=set(IMPLEMENTED_CAUSAL_RUNNERS[method][0]),
            switches=set(IMPLEMENTED_CAUSAL_RUNNERS[method][1]),
        )
        for method in args.methods
    }
    for row in rows:
        method = str(row.get("method_id") or "")
        if method in index_fingerprints_by_method:
            row["index_fingerprints"] = index_fingerprints_by_method[method]
            row["provider_seed"] = runtime.retrieval.provider_seed
    values: dict[str, list[float | None]] = {method: [] for method in args.methods}
    failures: list[dict[str, Any]] = [
        {
            "method_id": item.get("method_id"),
            "case_id": item.get("case_id"),
            "failure_type": item.get("failure_type"),
        }
        for item in rows
        if item.get("method_status") == "failed"
    ]
    completed_since_checkpoint = 0

    for method in args.methods:
        disabled_modules, switches = IMPLEMENTED_CAUSAL_RUNNERS[method]
        for case_index, case in enumerate(cases):
            key = f"{method}:{case.get('case_id')}"
            if completed.get(key):
                existing = rows_by_key.get(key)
                if existing:
                    values[method].append(
                        float(bool((existing.get("metrics") or {}).get("plan_validity")))
                        if existing.get("method_status") == "completed" else None
                    )
                continue
            started = time.perf_counter()
            try:
                snapshots = case.get("dynamic_snapshots") or []
                payload = run_full_pipeline(
                    str((case.get("input") or {}).get("scenario") or ""),
                    disabled_modules=set(disabled_modules),
                    escp_disabled_components=set(switches),
                    feature_switches=set(switches),
                    resource_bundle=bundle,
                    runtime_config=runtime,
                    tool_dynamic_state=(snapshots[-1] if snapshots else None),
                )
                measured = evaluate_case_metrics(payload, case)
                measured["plan_validity"] = bool((payload.get("escp_result") or {}).get("verification_result", {}).get("plan_valid"))
                failure_reasons = classify_plan_failure(payload, measured)
                stage_verified, checks = _stage_switch_verified(payload, set(disabled_modules), set(switches))
                row = {
                    "run_key": key, "method_id": method, "case_id": case.get("case_id"), "split": case.get("split"),
                    "baseline_protocol": "causal_reexecution", "causal_claim": True,
                    "method_status": "completed", "deterministic": True,
                    "experiment_seed": None, "seed_status": "not_applicable",
                    "provider_seed": runtime.retrieval.provider_seed,
                    "disabled_modules": sorted(disabled_modules), "disabled_components": sorted(switches),
                    "stage_switch_verified": stage_verified, "stage_switch_checks": checks,
                    "config_fingerprint": _fingerprint({"method": method, "modules": sorted(disabled_modules), "switches": sorted(switches), "runtime": runtime.to_resolved_dict()}),
                    "resource_fingerprint": bundle.manifest["resource_bundle_sha256"],
                    "index_fingerprints": index_fingerprints_by_method[method],
                    "runtime_seconds": round(time.perf_counter() - started, 6),
                    "metrics": measured, "real_world_execution_allowed": False,
                    "plan_failure_reasons": failure_reasons,
                    "verification_result": (payload.get("escp_result") or {}).get("verification_result", {}),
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
            rows_by_key[key] = row
            completed[key] = True
            completed_since_checkpoint += 1
            if completed_since_checkpoint >= 25:
                _write(checkpoint_path, {"case_set_hash": case_set_hash, "method_set_hash": method_set_hash, "completed": completed, "rows": rows})
                completed_since_checkpoint = 0

    unimplemented = sorted(set(CAUSAL_ABLATIONS) - set(IMPLEMENTED_CAUSAL_RUNNERS))
    completed_rows = [item for item in rows if item.get("method_status") == "completed" and item.get("method_id") in args.methods and item.get("case_id") in case_ids]
    paired_case_count = len(cases) - len({item["case_id"] for item in failures})
    all_methods_requested = set(args.methods) == set(IMPLEMENTED_CAUSAL_RUNNERS)
    full_case_split = args.mode == "development" and args.case_limit == 0
    expected_run_count = len(args.methods) * len(cases)
    completed_run_count = len(completed_rows)
    failed_run_count = len(failures)
    switch_verification_failed_rows = [
        item for item in completed_rows if not item.get("stage_switch_verified")
    ]
    switch_verification_failed_count = len(switch_verification_failed_rows)
    missing_index_fingerprint_count = sum(
        not bool(item.get("index_fingerprints")) for item in completed_rows
    )
    matrix_complete = (
        all_methods_requested
        and completed_run_count == expected_run_count
        and failed_run_count == 0
        and switch_verification_failed_count == 0
        and missing_index_fingerprint_count == 0
    )
    output = {
        "schema_version": "escp-causal-ablation-results-v3",
        "experiment_name": "causal_ablation_smoke" if args.mode == "smoke" else "causal_ablation_development_full_split",
        "asset_mode": "development", "paper_eligible": False, "mode": args.mode,
        "benchmark_path": args.cases, "benchmark_sha256": hashlib.sha256(cases_path.read_bytes()).hexdigest(),
        "case_set_hash": case_set_hash, "case_count": len(cases), "case_limit": effective_limit,
        "full_split_requested": full_case_split,
        "method_count": len(args.methods),
        "expected_run_count": expected_run_count,
        "completed_run_count": completed_run_count,
        "failed_run_count": failed_run_count,
        "switch_verification_failed_count": switch_verification_failed_count,
        "missing_index_fingerprint_count": missing_index_fingerprint_count,
        "method_matrix_status": "complete" if matrix_complete else ("incomplete_with_failures" if failures else ("incomplete_switch_verification" if switch_verification_failed_count else ("incomplete_missing_index_fingerprints" if missing_index_fingerprint_count else "partial_explicit_method_selection"))),
        "development_run_status": "full_case_full_method_matrix" if full_case_split and all_methods_requested else ("full_case_partial_method_matrix" if full_case_split else "bounded_smoke_or_subset"),
        "rows": rows, "failed_cases": failures, "implemented_methods": list(args.methods),
        "not_implemented_methods": unimplemented, "metric_summary": _metric_summary(completed_rows),
        "sample_status": "insufficient_sample" if paired_case_count < 30 else "development_ci_eligible",
        "paired_case_count": paired_case_count, "real_world_execution_allowed": False,
        "provider_status": {
            "dense": runtime.retrieval.dense_provider,
            "reranker": runtime.retrieval.reranker_provider,
            "provider_seed": runtime.retrieval.provider_seed,
            "paid_api_calls": 0,
        },
    }
    _write(checkpoint_path, {"case_set_hash": case_set_hash, "method_set_hash": method_set_hash, "completed": completed, "rows": rows})
    implemented_payload = {"method_status": "implemented", "methods": list(args.methods), "implemented_count": len(args.methods), "case_count": len(cases), "switch_validation_required": True}
    unimplemented_payload = {"method_status": "not_implemented", "methods": unimplemented, "not_implemented_count": len(unimplemented), "excluded_from_means": True}
    stats = compare_paired(values, full_method="4a_4b_4c", protocol="development") if "4a_4b_4c" in values else {"statistical_status": "full_method_not_run"}
    stats.update({"paired_case_count": paired_case_count, "sample_status": output["sample_status"], "paper_eligible": False})
    failure_distribution = build_failure_distribution(rows)
    switch_methods = []
    for method in args.methods:
        method_rows = [item for item in completed_rows if item.get("method_id") == method]
        disabled_modules, switches = IMPLEMENTED_CAUSAL_RUNNERS[method]
        fingerprints = sorted({str(item.get("config_fingerprint")) for item in method_rows})
        violations = [item.get("case_id") for item in method_rows if not item.get("stage_switch_verified")]
        switch_methods.append({
            "method_id": method,
            "disabled_modules": sorted(disabled_modules),
            "disabled_switches": sorted(switches),
            "expected_run_count": len(cases),
            "verified_run_count": len(method_rows) - len(violations),
            "observed_nonzero_call_count": len(violations),
            "violating_case_ids": violations,
            "config_fingerprints": fingerprints,
            "switch_calls_zero": not violations,
        })
    method_fingerprints = {
        item["method_id"]: tuple(item["config_fingerprints"])
        for item in switch_methods
    }
    switch_report = {
        "schema_version": "escp-switch-reality-v1",
        "method_count": len(args.methods),
        "case_count": len(cases),
        "expected_run_count": expected_run_count,
        "verified_run_count": completed_run_count - switch_verification_failed_count,
        "switch_verification_failed_count": switch_verification_failed_count,
        "all_switch_calls_zero": switch_verification_failed_count == 0,
        "unique_method_config_fingerprint_count": len(set(method_fingerprints.values())),
        "all_method_config_fingerprints_unique": len(set(method_fingerprints.values())) == len(method_fingerprints),
        "methods": switch_methods,
        "real_world_execution_allowed": False,
    }
    for relative, payload in ((output_relative, output), (args.implemented_output, implemented_payload), (args.unimplemented_output, unimplemented_payload), (args.statistics_output, stats), (args.failures_output, {"schema_version": "escp-ablation-failures-v1", "failure_count": len(failures), "failures": failures}), (args.failure_distribution_output, failure_distribution), (args.switch_report_output, switch_report)):
        _write(ROOT / relative, payload)
    print(json.dumps({"methods": len(args.methods), "cases": len(cases), "runs": len(rows), "failed": len(failures), "not_implemented": len(unimplemented), "output": output_relative}, indent=2))
    return 0 if not failures and not switch_verification_failed_count else 1


raise SystemExit(main())
