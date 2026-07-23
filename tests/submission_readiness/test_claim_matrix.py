from __future__ import annotations

from pathlib import Path

from scripts.submission.validate_claim_matrix import validate


ROOT = Path(__file__).resolve().parents[2]


def test_claim_matrix_schema_status_and_unsupported_inventory() -> None:
    paper = ROOT / "docs" / "paper" / "fse_seams_v1"
    result = validate(
        paper / "claim_evidence_matrix.csv", paper / "unsupported_claims.md"
    )
    assert result["status"] == "PASS", result["errors"]
    assert result["claim_count"] == 13
    assert result["column_count"] == 20
    assert result["status_counts"]["CONTRADICTED"] == 2
    assert result["status_counts"]["PENDING_EXTERNAL_VALIDATION"] == 1
