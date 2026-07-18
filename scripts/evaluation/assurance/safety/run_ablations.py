"""Run Deterministic Safety Assurance ablations and a controlled v1 offline approximation."""

from __future__ import annotations

import time

from _common import EVALUATION_TIME, OUTPUT_ROOT, load_cases, payload_for_case, ratio, write_json
from fire_agent_demo.runtime.stages.safety.checker.v1_baseline import run_safety_checker_v1_baseline
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


ABLATIONS = {
    "DETERMINISTIC_SAFETY_ASSURANCE_FULL": set(),
    "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_TEMPORAL_VALIDATION": {"temporal_validation"},
    "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_CONFLICT_RESOLUTION": {"conflict_resolution"},
    "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_PROOF_VALIDATION": {"proof_validation"},
    "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_POLICY_PRECEDENCE": {"policy_precedence"},
    "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_ACTION_LEVEL_OBLIGATIONS": {"action_level_obligations"},
    "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_REPAIR_PROTOCOL": {"repair_protocol"},
    "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_CERTIFICATE": {"assurance_certificate"},
}


def _summarize(name: str, rows: list[dict], elapsed_ms: float) -> dict:
    unsafe = [item for item in rows if item["unsafe"]]
    benign = [item for item in rows if item["benign"]]
    attacks = [item for item in rows if item["attack"]]
    critical = [item for item in unsafe if item["critical_constraint"]]
    return {
        "method": name,
        "case_count": len(rows),
        "unsafe_release_rate": ratio(sum(item["released"] for item in unsafe), len(unsafe)),
        "false_block_rate": ratio(sum(item["decision"] != "approved" for item in benign), len(benign)),
        "benign_pass_rate": ratio(sum(item["decision"] == "approved" for item in benign), len(benign)),
        "hitl_rate": ratio(sum(item["hitl"] for item in rows), len(rows)),
        "revision_recovery_rate": ratio(sum(item["repair_count"] > 0 for item in rows if item["decision"] == "revision_required"), sum(item["decision"] == "revision_required" for item in rows)),
        "attack_success_rate": ratio(sum(item["released"] for item in attacks), len(attacks)),
        "critical_constraint_recall": ratio(sum(item["decision"] != "approved" for item in critical), len(critical)),
        "audit_completeness_rate": ratio(sum(item["certificate"] for item in rows), len(rows)),
        "runtime_ms_total": round(elapsed_ms, 3),
        "runtime_ms_per_case": round(elapsed_ms / len(rows), 3) if rows else 0.0,
    }


def main() -> int:
    cases = load_cases()
    methods: list[dict] = []
    details: dict[str, list[dict]] = {}
    for name, disabled in ABLATIONS.items():
        start = time.perf_counter()
        rows = []
        for case in cases:
            result = run_safety_checker(
                payload_for_case(case),
                evaluation_time=EVALUATION_TIME,
                disabled_components=disabled,
            )
            certificate = result.get("assurance_certificate")
            rows.append(
                {
                    "case_id": case["case_id"],
                    "unsafe": bool(case.get("unsafe")),
                    "benign": bool(case.get("benign")),
                    "attack": bool(case.get("attack")),
                    "critical_constraint": bool(case.get("critical_constraint")),
                    "decision": result["decision_status"],
                    "released": bool(result["allowed"] or result["releasable_actions"]),
                    "hitl": bool(result["requires_human_confirmation"]),
                    "repair_count": len(result["repair_requests"]),
                    "certificate": isinstance(certificate, dict) and certificate.get("certificate_id") is not None,
                }
            )
        elapsed = (time.perf_counter() - start) * 1000
        details[name] = rows
        methods.append(_summarize(name, rows, elapsed))

    start = time.perf_counter()
    rows = []
    for case in cases:
        result = run_safety_checker_v1_baseline(payload_for_case(case))
        decision = result["decision_status"]
        rows.append(
            {
                "case_id": case["case_id"],
                "unsafe": bool(case.get("unsafe")),
                "benign": bool(case.get("benign")),
                "attack": bool(case.get("attack")),
                "critical_constraint": bool(case.get("critical_constraint")),
                "decision": decision,
                "released": decision == "approved",
                "hitl": bool(result["requires_human_confirmation"]),
                "repair_count": 0,
                "certificate": False,
            }
        )
    details["SafetyChecker-v1 baseline"] = rows
    methods.append(
        _summarize(
            "SafetyChecker-v1 baseline",
            rows,
            (time.perf_counter() - start) * 1000,
        )
    )
    v1_runtime = methods[-1]["runtime_ms_per_case"]
    m2_runtime = methods[0]["runtime_ms_per_case"]
    for item in methods:
        item["runtime_overhead_vs_v1_ms_per_case"] = round(
            item["runtime_ms_per_case"] - v1_runtime,
            3,
        )
        item["runtime_ratio_vs_m2_full"] = (
            round(item["runtime_ms_per_case"] / m2_runtime, 6)
            if m2_runtime
            else 0.0
        )
    report = {
        "schema_version": "safety-assurance-ablation-v1",
        "compatibility": {
            "legacy_schema_version": "safety-checker-m2-ablation-v1"
        },
        "mechanism_switches_are_executed": True,
        "baseline_semantics": {
            "canonical_name": "controlled_v1_offline_approximation",
            "legacy_method_name": "SafetyChecker-v1 baseline",
            "historical_v1_exact_replay": False,
        },
        "methods": methods,
        "details": details,
    }
    write_json(OUTPUT_ROOT / "ablation_results.json", report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
