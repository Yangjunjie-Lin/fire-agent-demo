from __future__ import annotations

from pathlib import Path

import jsonschema

from fire_agent_demo.evaluation.external.deepeval_v1.case_builder import normalize_case
from fire_agent_demo.evaluation.external.deepeval_v1.io import read_json


REPO_ROOT = Path(__file__).resolve().parents[4]
SCHEMA_ROOT = REPO_ROOT / "schemas/deepeval_external_v1"


def test_external_prediction_and_normalized_case_schemas(
    canonical_case, external_prediction
) -> None:
    jsonschema.validate(
        external_prediction, read_json(SCHEMA_ROOT / "external_prediction.schema.json")
    )
    jsonschema.validate(
        normalize_case(canonical_case), read_json(SCHEMA_ROOT / "normalized_case.schema.json")
    )


def test_all_schemas_are_valid() -> None:
    for path in SCHEMA_ROOT.glob("*.schema.json"):
        jsonschema.Draft202012Validator.check_schema(read_json(path))
