from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_duplicate_controls_are_reported_and_bounded() -> None:
    report = json.loads((ROOT / "sampling_report.json").read_text(encoding="utf-8"))
    assert report["exact_duplicate_rate"] == 0.0
    assert report["near_duplicate_rate"] <= 0.10
    assert report["normalized_text_duplicate_rate"] <= 0.05
    assert 0.0 <= report["evidence_overlap_rate"] <= 1.0
    assert report["semantic_cluster_method"].endswith("no remote embedding")
