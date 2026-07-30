from __future__ import annotations

import copy
from pathlib import Path

import jsonschema
import pytest

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.case_builder import normalize_case
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.io import read_json, read_jsonl
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.schema_validation import (
    ExternalEvaluationContractValidator,
)


REPO_ROOT = Path(__file__).resolve().parents[4]
SCHEMA_ROOT = REPO_ROOT / "schemas/deepeval_external_v1"
FIXTURES = REPO_ROOT / "tests/fixtures/deepeval_external/runs"


def test_external_prediction_and_normalized_case_schemas(
    canonical_case, external_prediction
) -> None:
    validator = ExternalEvaluationContractValidator()
    validator.validate_external_prediction(external_prediction)
    validator.validate_normalized_case(normalize_case(canonical_case))


def test_all_schemas_are_valid() -> None:
    for path in SCHEMA_ROOT.glob("*.schema.json"):
        jsonschema.Draft202012Validator.check_schema(read_json(path))


def test_public_fixture_run_satisfies_strict_runtime_contracts() -> None:
    validator = ExternalEvaluationContractValidator()
    for run_name in ("fireagent", "baseline"):
        validator.validate_run_manifest(read_json(FIXTURES / run_name / "manifest.json"))
        validator.validate_per_case_results(
            read_jsonl(FIXTURES / run_name / "per_case_results.jsonl")
        )


def test_manifest_schema_accepts_anthropic_compatible_judge() -> None:
    validator = ExternalEvaluationContractValidator()
    manifest = read_json(FIXTURES / "fireagent/manifest.json")
    manifest["judge_adapter"] = "anthropic_compatible"
    manifest["judge_config"]["adapter"] = "anthropic_compatible"
    manifest["judge_config"]["anthropic_version_env"] = (
        "DEEPEVAL_JUDGE_ANTHROPIC_VERSION"
    )
    validator.validate_run_manifest(manifest)


def test_per_case_schema_accepts_anthropic_compatible_judge() -> None:
    validator = ExternalEvaluationContractValidator()
    result = read_jsonl(FIXTURES / "fireagent/per_case_results.jsonl")[0]
    result["judge"]["adapter"] = "anthropic_compatible"
    result["judge"]["provider_id"] = result["judge"]["provider"]
    validator.validate_per_case_result(result)


def test_invalid_per_case_manifest_and_comparison_are_rejected() -> None:
    validator = ExternalEvaluationContractValidator()
    result = read_jsonl(FIXTURES / "fireagent/per_case_results.jsonl")[0]
    invalid_result = copy.deepcopy(result)
    invalid_result["eligibility_status"] = "safe_enough"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate_per_case_result(invalid_result)
    manifest = read_json(FIXTURES / "fireagent/manifest.json")
    invalid_manifest = copy.deepcopy(manifest)
    invalid_manifest["effective_config_sha256"] = "not-a-sha"
    with pytest.raises(jsonschema.ValidationError):
        validator.validate_run_manifest(invalid_manifest)
    invalid_manifest = copy.deepcopy(manifest)
    invalid_manifest["actual_max_retrieval_context_count"] = (
        invalid_manifest["retrieval_top_k"] + 1
    )
    with pytest.raises(jsonschema.ValidationError, match="must not exceed"):
        validator.validate_run_manifest(invalid_manifest)
    invalid_manifest = copy.deepcopy(manifest)
    invalid_manifest["judge_config"]["adapter"] = "openai_compatible"
    with pytest.raises(jsonschema.ValidationError, match="must match"):
        validator.validate_run_manifest(invalid_manifest)
    invalid_manifest = copy.deepcopy(manifest)
    invalid_manifest["judge_provider"] = "different-provider"
    with pytest.raises(jsonschema.ValidationError, match="deprecated judge_provider"):
        validator.validate_run_manifest(invalid_manifest)
    invalid_comparison = {
        "schema_version": "fireagent-deepeval-comparison-v1",
        "comparison_valid": False,
        "compatibility_errors": [],
        "publication_eligible": False,
        "execution_class": "development",
        "systems": [],
        "common_leaderboard": ["must-not-exist"],
        "rag_leaderboard": [],
    }
    with pytest.raises(jsonschema.ValidationError):
        validator.validate_comparison_report(invalid_comparison)
