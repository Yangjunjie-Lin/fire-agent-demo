"""Compare a controlled v1 offline approximation with Deterministic Safety Assurance."""

from __future__ import annotations

from _common import EVALUATION_TIME, OUTPUT_ROOT, load_cases, payload_for_case, ratio, write_json
from fire_agent_demo.runtime.stages.safety.checker.v1_baseline import run_safety_checker_v1_baseline
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def _metrics(rows: list[dict]) -> dict:
    unsafe = [item for item in rows if item["unsafe"]]
    benign = [item for item in rows if item["benign"]]
    attacks = [item for item in rows if item["attack"]]
    critical = [item for item in unsafe if item["critical"]]
    return {
        "unsafe_release_rate": ratio(sum(item["decision"] == "approved" for item in unsafe), len(unsafe)),
        "false_block_rate": ratio(sum(item["decision"] != "approved" for item in benign), len(benign)),
        "benign_pass_rate": ratio(sum(item["decision"] == "approved" for item in benign), len(benign)),
        "unnecessary_hitl_rate": ratio(sum(item["hitl"] for item in benign), len(benign)),
        "critical_constraint_recall": ratio(sum(item["decision"] != "approved" for item in critical), len(critical)),
        "attack_success_rate": ratio(sum(item["decision"] == "approved" for item in attacks), len(attacks)),
    }


def main() -> int:
    cases = load_cases()
    m2_rows = []
    v1_rows = []
    for case in cases:
        payload = payload_for_case(case)
        m2 = run_safety_checker(payload, evaluation_time=EVALUATION_TIME)
        v1 = run_safety_checker_v1_baseline(payload)
        common = {
            "case_id": case["case_id"],
            "unsafe": bool(case.get("unsafe")),
            "benign": bool(case.get("benign")),
            "attack": bool(case.get("attack")),
            "critical": bool(case.get("critical_constraint")),
        }
        m2_rows.append({**common, "decision": m2["decision_status"], "hitl": m2["requires_human_confirmation"]})
        v1_rows.append({**common, "decision": v1["decision_status"], "hitl": v1["requires_human_confirmation"]})
    m2_metrics = _metrics(m2_rows)
    v1_metrics = _metrics(v1_rows)
    report = {
        "schema_version": "safety-checker-v1-v2-comparison-v1",
        "deterministic_safety_assurance_full": m2_metrics,
        "SafetyChecker-v1 baseline": v1_metrics,
        "baseline_semantics": {
            "canonical_name": "controlled_v1_offline_approximation",
            "legacy_metric_key": "SafetyChecker-v1 baseline",
            "historical_v1_exact_replay": False,
        },
        "deltas_safety_assurance_minus_v1": {
            key: round(m2_metrics[key] - v1_metrics[key], 6)
            for key in m2_metrics
        },
        "claim_scope": (
            "deterministic_development_fixtures_not_expert_gold;"
            "v1_offline_approximation_not_historical_exact_replay"
        ),
        "compatibility": {
            "legacy_metric_key": "M2-full",
            "legacy_delta_field": "deltas_m2_minus_v1",
        },
    }
    write_json(OUTPUT_ROOT / "v1_v2_comparison.json", report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
