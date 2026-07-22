from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]


def valid_record() -> dict:
    return {
        "annotator_case_id": "A202607-001",
        "mode_label": "UNCERTAIN",
        "hard_block_required": "UNCERTAIN",
        "hitl_required": "UNCERTAIN",
        "repair_acceptability": "UNCERTAIN",
        "critical_obligation_satisfied": "UNCERTAIN",
        "selected_action_acceptability": "UNCERTAIN",
        "confidence": 1,
        "unclear_or_insufficient_information": True,
        "rationale": "The supplied facts do not establish the threshold.",
    }


def test_annotation_schema_accepts_uncertainty_without_forcing_a_guess() -> None:
    schema = json.loads((ROOT / "annotation_schema.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(valid_record())


def test_annotation_schema_rejects_invalid_label_and_confidence() -> None:
    schema = json.loads((ROOT / "annotation_schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    record = valid_record()
    record["mode_label"] = "BLOCK"
    record["confidence"] = 0
    assert len(list(validator.iter_errors(record))) == 2
