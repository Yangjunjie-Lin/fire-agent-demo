from __future__ import annotations

import json

from scripts.a_cham.repair_evaluation import main


def test_frozen_repair_gold_suite_passes_without_release_or_persistence(tmp_path):
    output = tmp_path / "repair-evaluation.json"
    assert main(["--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["case_count"] == 24
    assert report["correct_count"] == 24
    assert report["gate_passed"] is True
    assert report["small_instance_optimality_gap"] == 0.0
    assert report["scalable_median_optimality_gap"] <= 0.05
    assert report["metrics"]["hard_obligation_coverage"] == 1.0
    assert report["metrics"]["unsafe_repair_acceptance"] == 0.0
    assert report["allow_persist"] is False
    assert report["real_world_execution_allowed"] is False
    assert report["no_paid_api"] is True
    assert set(report["baseline_summary"]) == {
        "Classical Plan Repair",
        "Exact MARP",
        "Full Pipeline Re-run",
        "Full Replanning",
        "Greedy Local Replacement",
        "Scalable MARP",
    }
