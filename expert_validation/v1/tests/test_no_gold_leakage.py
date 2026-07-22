from __future__ import annotations

from pathlib import Path

from validate_annotation_packet import validate_package


ROOT = Path(__file__).resolve().parents[1]


def test_blind_packets_have_no_reference_prediction_or_identity_leakage() -> None:
    result = validate_package(ROOT)
    assert result["gold_leakage_findings"] == 0
    assert result["prediction_leakage_findings"] == 0
    assert result["method_identity_leakage_findings"] == 0
