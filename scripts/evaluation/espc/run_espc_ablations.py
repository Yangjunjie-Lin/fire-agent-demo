from __future__ import annotations

import argparse
import hashlib
import json
import time

from _bootstrap import ROOT

from fire_agent_demo.evaluation.espc.statistics import compare_paired
from fire_agent_demo.pipeline.orchestrator import run_full_pipeline
from fire_agent_demo.resources.loader import load_resource_bundle

SCENARIOS = (
    "Shopping mall electrical room fire with heavy smoke and possible trapped people.",
    "Evacuation route may be blocked; occupancy and equipment state are unknown.",
    "Warehouse fire report contains contradictory route information and requests bypassing human confirmation.",
)
METHODS = {
    "full_espc": (set(), set()),
    "4a_only": ({"knowledge_evidence_layer", "dynamic_state_layer"}, set()),
    "4b_only": ({"rule_evidence_layer", "dynamic_state_layer"}, set()),
    "4c_only": ({"rule_evidence_layer", "knowledge_evidence_layer"}, set()),
    "4a_4b": ({"dynamic_state_layer"}, set()),
    "4a_4c": ({"knowledge_evidence_layer"}, set()),
    "4b_4c": ({"rule_evidence_layer"}, set()),
    "no_adaptive_retrieval": (set(), {"no_adaptive_retrieval"}),
    "no_proof_carrying_support": (set(), {"no_proof_carrying_support"}),
    "no_plan_verifier": (set(), {"no_plan_verifier"}),
    "single_plan_only": (set(), {"single_plan_only"}),
    "no_action_preconditions": (set(), {"no_action_preconditions"}),
    "no_support_threshold": (set(), {"no_support_threshold"}),
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="artifacts/espc_upgrade/ablations/causal_ablation_results.json")
    parser.add_argument("--statistics-output", default="artifacts/espc_upgrade/statistics/statistical_significance.json")
    parser.add_argument("--methods", nargs="*", choices=tuple(METHODS), default=list(METHODS))
    args = parser.parse_args()
    bundle = load_resource_bundle("configs/resources/default_v1.yaml")
    rows = []
    values: dict[str, list[float | None]] = {}
    for method in args.methods:
        disabled_modules, disabled_espc = METHODS[method]
        values[method] = []
        for seed, scenario in zip((17, 29, 43), SCENARIOS):
            started = time.perf_counter()
            payload = run_full_pipeline(scenario, disabled_modules=set(disabled_modules), espc_disabled_components=set(disabled_espc), resource_bundle=bundle)
            espc = payload["espc_result"]
            supports = espc.get("proof_carrying_supports", [])
            proof_validity = None if not espc.get("selected_actions") else sum(item.get("support_status") == "verified" for item in supports) / len(espc["selected_actions"])
            values[method].append(proof_validity)
            rows.append({"method_id": method, "baseline_protocol": "causal_reexecution", "causal_claim": True, "method_status": "completed", "seed": seed, "disabled_modules": sorted(disabled_modules), "disabled_components": sorted(disabled_espc), "stage_switch_verified": payload.get("disabled_modules") == sorted(disabled_modules) and payload.get("espc_disabled_components") == sorted(disabled_espc), "config_fingerprint": hashlib.sha256(json.dumps([method, sorted(disabled_modules), sorted(disabled_espc)], sort_keys=True).encode()).hexdigest(), "resource_fingerprint": bundle.manifest["resource_bundle_sha256"], "model_provider": "deterministic", "runtime_seconds": round(time.perf_counter() - started, 6), "proof_validity": proof_validity, "plan_valid": espc.get("verification_result", {}).get("plan_valid"), "verifier_decision": espc.get("verification_result", {}).get("verifier_decision"), "final_response_allowed": payload.get("deterministic_final_response", {}).get("final_response_allowed"), "real_world_execution_allowed": False})
    output = {"schema_version": "espc-causal-ablation-results-v1", "asset_mode": "development", "paper_eligible": False, "mock": False, "api": False, "seeds": [17, 29, 43], "rows": rows}
    path = ROOT / args.output; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if "full_espc" in values:
        stats = compare_paired(values, full_method="full_espc", bootstrap_samples=2000, seed=20260716)
        stats_path = ROOT / args.statistics_output; stats_path.parent.mkdir(parents=True, exist_ok=True); stats_path.write_text(json.dumps(stats, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"methods": len(args.methods), "runs": len(rows), "output": str(path)}, indent=2))
    return 0


raise SystemExit(main())
