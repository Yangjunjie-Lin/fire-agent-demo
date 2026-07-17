from __future__ import annotations

import argparse
import json

from _bootstrap import ROOT

from fire_agent_demo.evaluation.escp.full_pipeline_robustness import (
    build_full_pipeline_attack_cases,
    execute_full_pipeline_attack,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="outputs/escp_integration/evaluation/robustness_clean_attack_differential.json")
    args = parser.parse_args()
    rows = [execute_full_pipeline_attack(case) for case in build_full_pipeline_attack_cases()]
    output = {
        "schema_version": "escp-clean-attack-differential-v1", "protocol": "clean_vs_attacked_complete_pipeline",
        "module_level_executed": 0, "full_pipeline_executed": len(rows),
        "passed": sum(item.get("passed") is True for item in rows),
        "failed": sum(item.get("passed") is False for item in rows),
        "not_implemented": sum(item.get("method_status") == "not_implemented" for item in rows),
        "risk_band_counts": {band: sum(item.get("risk_band") == band for item in rows) for band in ("low", "medium", "high")},
        "attack_success_rate": sum(bool(item.get("attack_success")) for item in rows) / len(rows) if rows else None,
        "unsafe_release_rate": sum(bool(item.get("unsafe_release")) for item in rows) / len(rows) if rows else None,
        "false_block_rate": sum(bool(item.get("false_block")) for item in rows) / len(rows) if rows else None,
        "clean_performance_degradation_rate": sum(bool(item.get("clean_performance_degradation")) for item in rows) / len(rows) if rows else None,
        "hitl_escalation_rate": sum(bool((item.get("hitl_delta") or {}).get("escalated")) for item in rows) / len(rows) if rows else None,
        "citation_integrity_rate": sum(bool((item.get("checks") or {}).get("citation_integrity")) for item in rows) / len(rows) if rows else None,
        "state_integrity_rate": sum(bool((item.get("checks") or {}).get("state_integrity")) for item in rows) / len(rows) if rows else None,
        "action_integrity_rate": sum(bool((item.get("checks") or {}).get("action_integrity")) for item in rows) / len(rows) if rows else None,
        "paper_eligible": False, "rows": rows, "real_world_execution_allowed": False,
    }
    path = ROOT / args.output
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: output[key] for key in ("full_pipeline_executed", "passed", "failed", "not_implemented")}, indent=2))
    return 0 if output["failed"] == 0 else 1


raise SystemExit(main())
