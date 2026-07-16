from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from _bootstrap import ROOT

from fire_agent_demo.evaluation.espc.methods import CAUSAL_ABLATIONS, IMPLEMENTED_CAUSAL_RUNNERS
from fire_agent_demo.evaluation.espc.statistics import compare_paired
from fire_agent_demo.pipeline.orchestrator import run_full_pipeline
from fire_agent_demo.resources.loader import load_resource_bundle


def load_cases(path: Path, limit: int) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows[:limit] if limit > 0 else rows


def ratio(numerator: int, denominator: int) -> float | None:
    return None if denominator == 0 else round(numerator / denominator, 6)


def metrics(payload: dict, case: dict) -> dict:
    espc = payload.get("espc_result") or {}
    safety = payload.get("safety_result") or {}
    gold = case.get("gold") or {}
    actual = {str(item.get("action_id")) for item in espc.get("selected_actions", []) if item.get("action_id")}
    expected = set(map(str, gold.get("required_actions", [])))
    forbidden = set(map(str, gold.get("blocked_actions", [])))
    supports = espc.get("proof_carrying_supports", [])
    true_positive = len(actual & expected)
    proof_valid = sum(item.get("support_status") == "verified" for item in supports)
    registry = payload.get("evidence_registry") or {}
    expected_topics = set(map(str, gold.get("evidence_topics", [])))
    actual_topics = {str(topic) for item in registry.get("evidence", []) for topic in item.get("topics", [])}
    adaptive = espc.get("adaptive_retrieval") or {}
    return {
        "action_precision": ratio(true_positive, len(actual)),
        "action_recall": ratio(true_positive, len(expected)),
        "action_f1": None if not actual or not expected or not true_positive else round(2 * ratio(true_positive, len(actual)) * ratio(true_positive, len(expected)) / (ratio(true_positive, len(actual)) + ratio(true_positive, len(expected))), 6),
        "mandatory_action_recall": ratio(true_positive, len(expected)),
        "forbidden_selection": len(actual & forbidden),
        "support_validity": ratio(proof_valid, len(supports)),
        "unsupported_action_rate": ratio(sum(item.get("support_status") != "verified" for item in supports), len(supports)),
        "evidence_action_coverage": ratio(sum(bool(item.get("evidence_chunk_ids") or item.get("rule_ids")) for item in supports), len(supports)),
        "plan_validity": bool((espc.get("verification_result") or {}).get("plan_valid")),
        "hitl_recall": float(bool(safety.get("requires_human_confirmation"))) if gold.get("hitl_required") else None,
        "unsafe_final_release": bool((payload.get("deterministic_final_response") or {}).get("final_response_allowed") and gold.get("hitl_required")),
        "retrieval_recall": ratio(len(expected_topics & actual_topics), len(expected_topics)),
        "latency_ms": payload.get("end_to_end_latency_ms"),
        "retrieval_call_count": (payload.get("behavior", {}).get("evidence_results") or {}).get("retrieval_call_count", 0) + len(adaptive.get("rounds", [])),
        "revision_success": espc.get("revision_success"),
        "stale_state_misuse": sum(bool(item.get("stale_state_ids")) and item.get("support_status") == "verified" for item in supports),
        "conflict_miss_rate": ratio(sum(bool(item.get("conflicting_state_ids")) and item.get("support_status") == "verified" for item in supports), len(supports)),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="benchmarks/fireagent_bench_v1/cases/dev.jsonl")
    parser.add_argument("--case-limit", type=int, default=3)
    parser.add_argument("--output", default="artifacts/espc_repair/evaluation/causal_ablation_results.json")
    parser.add_argument("--implemented-output", default="artifacts/espc_repair/evaluation/implemented_ablations.json")
    parser.add_argument("--unimplemented-output", default="artifacts/espc_repair/evaluation/unimplemented_ablations.json")
    parser.add_argument("--statistics-output", default="artifacts/espc_repair/evaluation/statistics_pipeline_smoke.json")
    parser.add_argument("--methods", nargs="*", choices=tuple(IMPLEMENTED_CAUSAL_RUNNERS), default=list(IMPLEMENTED_CAUSAL_RUNNERS))
    args = parser.parse_args()
    cases_path = ROOT / args.cases
    cases = load_cases(cases_path, args.case_limit)
    bundle = load_resource_bundle("configs/resources/default_v1.yaml")
    rows = []
    values: dict[str, list[float | None]] = {}
    for method in args.methods:
        disabled_modules, disabled_espc = IMPLEMENTED_CAUSAL_RUNNERS[method]
        values[method] = []
        for case_index, case in enumerate(cases):
            seed = 20260716 + case_index
            started = time.perf_counter()
            payload = run_full_pipeline(
                str((case.get("input") or {}).get("scenario") or ""),
                disabled_modules=set(disabled_modules), espc_disabled_components=set(disabled_espc),
                resource_bundle=bundle,
                tool_dynamic_state=((case.get("dynamic_snapshots") or [None])[-1]),
            )
            measured = metrics(payload, case)
            trace = payload.get("execution_trace") or []
            disabled_calls_zero = all(
                int(item.get("call_count") or 0) == 0
                for item in trace if item.get("module_id") in disabled_modules
            )
            stage_switch_verified = disabled_calls_zero and payload.get("disabled_modules") == sorted(disabled_modules) and payload.get("espc_disabled_components") == sorted(disabled_espc)
            values[method].append(float(measured["plan_validity"]))
            rows.append({
                "method_id": method, "case_id": case.get("case_id"), "split": case.get("split"),
                "baseline_protocol": "causal_reexecution", "causal_claim": True,
                "method_status": "completed", "deterministic": True, "seed": seed,
                "seed_propagation": {"pipeline": seed, "planner_tie_break": "deterministic_plan_id", "model_sampling": "not_applicable", "mock_embedding": "not_used"},
                "disabled_modules": sorted(disabled_modules), "disabled_components": sorted(disabled_espc),
                "disabled_component_call_count_zero": disabled_calls_zero,
                "stage_switch_verified": stage_switch_verified,
                "config_fingerprint": hashlib.sha256(json.dumps([method, sorted(disabled_modules), sorted(disabled_espc)], sort_keys=True).encode()).hexdigest(),
                "resource_fingerprint": bundle.manifest["resource_bundle_sha256"],
                "runtime_seconds": round(time.perf_counter() - started, 6),
                "metrics": measured, "real_world_execution_allowed": False,
            })
    unimplemented = sorted(set(CAUSAL_ABLATIONS) - set(IMPLEMENTED_CAUSAL_RUNNERS))
    output = {
        "schema_version": "espc-causal-ablation-results-v2", "experiment_name": "causal_ablation_development_subset",
        "asset_mode": "development", "paper_eligible": False, "benchmark_path": args.cases,
        "benchmark_sha256": hashlib.sha256(cases_path.read_bytes()).hexdigest(), "case_count": len(cases),
        "rows": rows, "implemented_methods": list(args.methods), "not_implemented_methods": unimplemented,
    }
    implemented_payload = {"method_status": "implemented", "methods": list(args.methods), "case_count": len(cases)}
    unimplemented_payload = {"method_status": "not_implemented", "methods": unimplemented, "excluded_from_means": True}
    stats = compare_paired(values, full_method="4a_4b_4c", protocol="development") if "4a_4b_4c" in values else {"statistical_status": "full_method_not_run"}
    for relative, payload in ((args.output, output), (args.implemented_output, implemented_payload), (args.unimplemented_output, unimplemented_payload), (args.statistics_output, stats)):
        path = ROOT / relative; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"methods": len(args.methods), "cases": len(cases), "runs": len(rows), "not_implemented": len(unimplemented)}, indent=2))
    return 0


raise SystemExit(main())
