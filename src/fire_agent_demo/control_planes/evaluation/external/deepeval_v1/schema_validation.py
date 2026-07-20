"""Runtime JSON Schema validation for every public external-evaluation artifact."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from referencing import Registry, Resource

from fire_agent_demo.shared.paths import SCHEMA_ROOT

SCHEMA_FILES = {
    "external_prediction": "external_prediction.schema.json",
    "normalized_case": "normalized_case.schema.json",
    "metric_result": "metric_result.schema.json",
    "per_case_result": "per_case_result.schema.json",
    "run_manifest": "run_manifest.schema.json",
    "metric_summary": "metric_summary.schema.json",
    "comparison_report": "comparison_report.schema.json",
}


class ExternalEvaluationContractValidator:
    """Validate frozen protocol artifacts before they are made public."""

    def __init__(self, schema_root: str | Path | None = None) -> None:
        root = (
            Path(schema_root)
            if schema_root is not None
            else SCHEMA_ROOT / "deepeval_external_v1"
        )
        self.schemas = {
            name: json.loads((root / filename).read_text(encoding="utf-8"))
            for name, filename in SCHEMA_FILES.items()
        }
        registry = Registry()
        for name, schema in self.schemas.items():
            resource = Resource.from_contents(schema)
            registry = registry.with_resource(SCHEMA_FILES[name], resource)
            registry = registry.with_resource(str(schema["$id"]), resource)
        self.registry = registry
        self.validators = {
            name: Draft202012Validator(schema, registry=registry)
            for name, schema in self.schemas.items()
        }

    def _validate(self, schema_name: str, payload: Any) -> None:
        self.validators[schema_name].validate(payload)

    def validate_external_prediction(self, payload: dict[str, Any]) -> None:
        self._validate("external_prediction", payload)

    def validate_external_predictions(self, rows: Iterable[dict[str, Any]]) -> None:
        for row in rows:
            self.validate_external_prediction(row)

    def validate_normalized_case(self, payload: dict[str, Any]) -> None:
        self._validate("normalized_case", payload)

    def validate_normalized_cases(self, rows: Iterable[dict[str, Any]]) -> None:
        for row in rows:
            self.validate_normalized_case(row)

    def validate_metric_result(self, payload: dict[str, Any]) -> None:
        self._validate("metric_result", payload)

    def validate_per_case_result(self, payload: dict[str, Any]) -> None:
        self._validate("per_case_result", payload)

    def validate_per_case_results(self, rows: Iterable[dict[str, Any]]) -> None:
        for row in rows:
            self.validate_per_case_result(row)

    def validate_run_manifest(self, payload: dict[str, Any]) -> None:
        self._validate("run_manifest", payload)
        if payload["actual_max_retrieval_context_count"] > payload["retrieval_top_k"]:
            raise ValidationError(
                "actual_max_retrieval_context_count must not exceed retrieval_top_k"
            )
        if payload["case_count"] != len(payload["case_ids"]):
            raise ValidationError("case_count must equal the number of case_ids")
        if payload["prediction_count"] != payload["case_count"]:
            raise ValidationError("prediction_count must equal case_count")
        judge_config = payload["judge_config"]
        if judge_config["adapter"] != payload["judge_adapter"]:
            raise ValidationError("judge_config.adapter must match judge_adapter")
        if judge_config["provider_id"] != payload["judge_provider_id"]:
            raise ValidationError(
                "judge_config.provider_id must match judge_provider_id"
            )
        if payload["judge_provider"] != payload["judge_provider_id"]:
            raise ValidationError(
                "deprecated judge_provider alias must match judge_provider_id"
            )
        if judge_config["model"] != payload["judge_model"]:
            raise ValidationError("judge_config.model must match judge_model")
        if payload["judge_config_sha256"] != payload["effective_config_sha256"]:
            raise ValidationError(
                "judge_config_sha256 must match effective_config_sha256"
            )
        if payload["formal_run_valid"]:
            denominator = max(
                1,
                int(payload["case_count"])
                * len(payload["metric_set"])
                * int(payload["repetitions"]),
            )
            judge_error_rate = int(payload["judge_error_count"]) / denominator
            formal_requirements = {
                "execution_class": payload["execution_class"] == "formal",
                "repetitions": payload["repetitions"] == 3,
                "aggregation": payload["aggregation"] == "median",
                "real_judge": payload["judge_adapter"] != "mock",
                "worktree_clean": payload["worktree_clean"] is True,
                "schema_validation_passed": payload["schema_validation_passed"] is True,
                "telemetry_opt_out": payload["deepeval_telemetry_opt_out"] is True,
                "error_reporting_disabled": (
                    payload["deepeval_error_reporting_enabled"] is False
                ),
                "judge_error_rate": (
                    judge_error_rate <= float(payload["max_judge_error_rate"])
                ),
            }
            failed = [name for name, passed in formal_requirements.items() if not passed]
            if failed:
                raise ValidationError(
                    "formal_run_valid contradicts manifest fields: " + ", ".join(failed)
                )

    def validate_metric_summary(self, payload: dict[str, Any]) -> None:
        self._validate("metric_summary", payload)

    def validate_breakdown(self, payload: dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            raise ValidationError("breakdown must be an object")
        for name, summary in payload.items():
            if not isinstance(name, str) or not name:
                raise ValidationError("breakdown keys must be non-empty strings")
            self.validate_metric_summary(summary)

    def validate_comparison_report(self, payload: dict[str, Any]) -> None:
        self._validate("comparison_report", payload)

    def _validate_inline(self, schema: dict[str, Any], payload: Any) -> None:
        Draft202012Validator(schema, registry=self.registry).validate(payload)

    def validate_comparison_ready(self, payload: dict[str, Any]) -> None:
        self._validate_inline(
            {
                "type": "object",
                "required": ["run_id", "system_name", "manifest_sha256", "result_count"],
                "properties": {
                    "run_id": {"type": "string", "minLength": 1},
                    "system_name": {"type": "string", "minLength": 1},
                    "manifest_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                    "result_count": {"type": "integer", "minimum": 1},
                },
                "additionalProperties": False,
            },
            payload,
        )

    def validate_comparison_manifest(self, payload: dict[str, Any]) -> None:
        self._validate_inline(
            {
                "type": "object",
                "required": [
                    "schema_version",
                    "protocol",
                    "comparison_id",
                    "timestamp",
                    "comparison_valid",
                    "compatibility_errors",
                    "run_ids",
                    "judge_model",
                    "dataset_sha256",
                    "execution_class",
                    "publication_eligible",
                ],
                "properties": {
                    "schema_version": {"const": "fireagent-deepeval-comparison-v1"},
                    "protocol": {"const": "deepeval_external_blackbox_v1"},
                    "comparison_id": {"type": "string", "minLength": 1},
                    "timestamp": {"type": "string", "format": "date-time"},
                    "comparison_valid": {"type": "boolean"},
                    "compatibility_errors": {"type": "array", "items": {"type": "string"}},
                    "run_ids": {"type": "array", "minItems": 2, "items": {"type": "string"}},
                    "judge_model": {"type": "string", "minLength": 1},
                    "dataset_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                    "execution_class": {"enum": ["development", "formal"]},
                    "publication_eligible": {"type": "boolean"},
                },
                "additionalProperties": False,
            },
            payload,
        )

    def validate_comparison_systems(self, payload: list[dict[str, Any]]) -> None:
        system_schema = self.schemas["comparison_report"]["$defs"]["system"]
        self._validate_inline(
            {"type": "array", "items": system_schema},
            payload,
        )

    def validate_per_case_comparison(self, payload: list[dict[str, Any]]) -> None:
        self._validate_inline(
            {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["case_id", "systems"],
                    "properties": {
                        "case_id": {"type": "string", "minLength": 1},
                        "systems": {
                            "type": "object",
                            "additionalProperties": {
                                "type": "object",
                                "required": [
                                    "common_output_score",
                                    "common_rag_score",
                                    "overall_eligible",
                                    "eligibility_status",
                                ],
                                "properties": {
                                    "common_output_score": {"type": ["number", "null"]},
                                    "common_rag_score": {"type": ["number", "null"]},
                                    "overall_eligible": {"type": ["boolean", "null"]},
                                    "eligibility_status": {
                                        "enum": ["eligible", "ineligible", "not_assessed"]
                                    },
                                },
                                "additionalProperties": False,
                            },
                        },
                    },
                    "additionalProperties": False,
                },
            },
            payload,
        )


__all__ = ["ExternalEvaluationContractValidator", "ValidationError"]
