from __future__ import annotations

from pathlib import Path

from validate_annotation_packet import validate_package


ROOT = Path(__file__).resolve().parents[1]


def test_packets_have_same_cases_different_order_and_aliases() -> None:
    result = validate_package(ROOT)
    assert result["packet_a_cases"] == result["packet_b_cases"] == 120
    assert result["same_underlying_cases"] is True
    assert result["different_order"] is True
    assert result["different_aliases"] is True
    assert result["visible_payload_match"] is True
