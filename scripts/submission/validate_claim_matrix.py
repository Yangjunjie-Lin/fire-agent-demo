"""Validate the frozen FSE/SEAMS claim matrix and prohibited wording inventory."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


REQUIRED_FIELDS = (
    "claim_id",
    "research_question",
    "claim_text",
    "claim_scope",
    "contribution_type",
    "current_status",
    "evidence_level",
    "primary_evidence_paths",
    "supporting_evidence_paths",
    "metrics",
    "current_values",
    "preregistered_target",
    "statistical_status",
    "assumptions",
    "known_limitations",
    "threats_to_validity",
    "pending_work",
    "allowed_paper_wording",
    "forbidden_paper_wording",
    "venue_relevance",
)
ALLOWED_STATUS = {
    "SUPPORTED",
    "SUPPORTED_WITH_QUALIFICATION",
    "PARTIALLY_SUPPORTED",
    "PENDING_EXTERNAL_VALIDATION",
    "NOT_SIGNIFICANT",
    "NOT_SUPPORTED",
    "CONTRADICTED",
}
ALLOWED_EVIDENCE = {
    "MACHINE_CHECKED_PROOF",
    "PROOF_SKETCH_WITH_TESTING",
    "EXHAUSTIVE_FINITE_TESTING",
    "DIFFERENTIAL_TESTING",
    "CONTROLLED_EMPIRICAL_EVIDENCE",
    "EXPERT_VALIDATED",
    "EMPIRICAL_ONLY",
    "PENDING",
}
PROHIBITED_SENTENCES = (
    "A-CHAM is universally safe.",
    "The four properties are formally proved.",
    "A-CHAM significantly reduces latency.",
    "A-CHAM achieves at least 40% verification-scope reduction.",
    "A-CHAM significantly outperforms all baselines.",
    "DAP-Bench reflects expert consensus.",
    "The three domains demonstrate broad real-world generalization.",
    "The system is production ready.",
)


def validate(matrix_path: Path, unsupported_path: Path) -> dict[str, Any]:
    with matrix_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        columns = tuple(reader.fieldnames or ())
    errors: list[str] = []
    if columns != REQUIRED_FIELDS:
        errors.append("claim matrix columns do not match the frozen 20-field schema")
    if len(rows) < 10:
        errors.append("claim matrix must contain at least 10 claims")
    if len({row["claim_id"] for row in rows}) != len(rows):
        errors.append("duplicate claim_id")
    for row in rows:
        if any(not row.get(field, "").strip() for field in REQUIRED_FIELDS):
            errors.append(f"{row.get('claim_id')}: empty required field")
        if row.get("current_status") not in ALLOWED_STATUS:
            errors.append(f"{row.get('claim_id')}: invalid status")
        if row.get("evidence_level") not in ALLOWED_EVIDENCE:
            errors.append(f"{row.get('claim_id')}: invalid evidence level")
        if row.get("evidence_level") in {"MACHINE_CHECKED_PROOF", "EXPERT_VALIDATED"}:
            errors.append(f"{row.get('claim_id')}: unsupported evidence level in Phase A")
    by_id = {row["claim_id"]: row for row in rows}
    expected = {
        "C8": "CONTRADICTED",
        "C9": "NOT_SIGNIFICANT",
        "C10": "PENDING_EXTERNAL_VALIDATION",
        "C13": "NOT_SUPPORTED",
    }
    for claim_id, status in expected.items():
        if by_id.get(claim_id, {}).get("current_status") != status:
            errors.append(f"{claim_id} must be {status}")
    unsupported = unsupported_path.read_text(encoding="utf-8")
    missing_sentences = [item for item in PROHIBITED_SENTENCES if item not in unsupported]
    if missing_sentences:
        errors.append(f"unsupported inventory missing: {missing_sentences}")
    counts = {
        status: sum(row["current_status"] == status for row in rows)
        for status in sorted(ALLOWED_STATUS)
    }
    return {
        "status": "PASS" if not errors else "FAIL",
        "claim_count": len(rows),
        "column_count": len(columns),
        "status_counts": counts,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paper-root", type=Path)
    args = parser.parse_args()
    root = args.paper_root or Path(__file__).resolve().parents[2] / "docs" / "paper" / "fse_seams_v1"
    result = validate(root / "claim_evidence_matrix.csv", root / "unsupported_claims.md")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
