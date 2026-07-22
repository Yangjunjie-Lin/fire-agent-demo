from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_frozen_sample_is_three_by_four_by_ten() -> None:
    report = json.loads((ROOT / "sampling_report.json").read_text(encoding="utf-8"))
    assert report["selected_count"] == 120
    assert report["domain_distribution"] == {
        "Data Center Fault": 40,
        "Fire Emergency": 40,
        "Industrial Incident": 40,
    }
    assert report["mode_distribution"] == {
        "GLOBAL_REPLAN": 30,
        "IMMEDIATE_SAFE_BLOCK": 30,
        "LOCAL_REPAIR": 30,
        "NO_OP": 30,
    }
    assert set(report["domain_mode_distribution"].values()) == {10}
    assert len(report["domain_mode_distribution"]) == 12


def test_noop_counterfactual_gap_is_disclosed() -> None:
    report = json.loads((ROOT / "sampling_report.json").read_text(encoding="utf-8"))
    assert report["source_candidate_pool_size"] == 2400
    assert report["derived_counterfactual_candidate_count"] == 300
    assert report["derived_selected_count"] == 30
    assert "NO_OP" not in report["preexisting_120_audit"]["mode_distribution"]
