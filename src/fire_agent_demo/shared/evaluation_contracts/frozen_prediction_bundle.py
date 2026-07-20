"""FrozenPredictionBundle contract: typed structures, load, validate, serialize.

This module is intentionally free of pipeline execution, judge execution,
metrics, provider transport, and safety/business decision logic. It only
defines the versioned artifact bridge between Internal System Evaluation and
External DeepEval.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from fire_agent_demo.shared.evaluation_contracts.hashes import sha256_file, sha256_json
from fire_agent_demo.shared.paths import PROJECT_ROOT

SCHEMA_VERSION = "frozen-prediction-bundle-v1"
PRODUCER_SUITE_INTERNAL = "internal_system_evaluation"
SCHEMA_PATH = (
    PROJECT_ROOT / "schemas" / "evaluation" / "frozen_prediction_bundle_v1.schema.json"
)

_SHA256_HEX_LEN = 64
_GIT_SHA_LEN = 40
_ZERO_SHA256 = "0" * _SHA256_HEX_LEN
_ZERO_GIT = "0" * _GIT_SHA_LEN

EXECUTION_CLASSES = frozenset({"fixture", "development", "formal"})
DEVELOPMENT_REQUIRED_FINGERPRINTS = (
    "producer_head_sha",
    "producer_base_sha",
    "dataset_sha256",
    "runtime_config_sha256",
    "provider_catalog_sha256",
    "capability_manifest_sha256",
    "prompt_sha256",
    "cases_sha256",
    "predictions_sha256",
)
FROZEN_CASE_REQUIRED_FIELDS = (
    "case_id",
    "scenario_input",
    "annotation_level",
    "metric_eligibility",
    "gold",
    "expected_output",
    "retrieval_context",
    "resource_references",
    "metadata",
)


@dataclass(frozen=True, slots=True)
class FrozenCaseRecord:
    """Canonical case payload embedded inside a FrozenPredictionBundle."""

    case_id: str
    scenario_input: Any = None
    annotation_level: str | None = None
    metric_eligibility: dict[str, Any] | None = None
    gold: dict[str, Any] | None = None
    expected_output: Any = None
    retrieval_context: Any = None
    resource_references: Any = None
    metadata: dict[str, Any] | None = None
    extras: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "case_id": self.case_id,
            "scenario_input": self.scenario_input,
            "annotation_level": self.annotation_level,
            "metric_eligibility": self.metric_eligibility,
            "gold": self.gold,
            "expected_output": self.expected_output,
            "retrieval_context": self.retrieval_context,
            "resource_references": self.resource_references,
            "metadata": self.metadata if self.metadata is not None else {},
        }
        if self.extras:
            payload.update(self.extras)
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> FrozenCaseRecord:
        known = set(FROZEN_CASE_REQUIRED_FIELDS)
        extras = {key: value for key, value in payload.items() if key not in known}
        metric = payload.get("metric_eligibility")
        gold = payload.get("gold")
        metadata = payload.get("metadata")
        return cls(
            case_id=str(payload["case_id"]),
            scenario_input=payload.get("scenario_input"),
            annotation_level=_optional_str(payload.get("annotation_level")),
            metric_eligibility=dict(metric) if isinstance(metric, Mapping) else None,
            gold=dict(gold) if isinstance(gold, Mapping) else None,
            expected_output=payload.get("expected_output"),
            retrieval_context=payload.get("retrieval_context"),
            resource_references=payload.get("resource_references"),
            metadata=dict(metadata) if isinstance(metadata, Mapping) else {},
            extras=extras,
        )


@dataclass(frozen=True, slots=True)
class FrozenPredictionRecord:
    """One sealed prediction row inside a FrozenPredictionBundle."""

    case_id: str
    model: str
    variant: str
    repetition: int
    actual_output: str | None = None
    external_prediction: dict[str, Any] | None = None
    real_world_execution_allowed: bool = False
    allow_persist: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)
    extras: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "case_id": self.case_id,
            "model": self.model,
            "variant": self.variant,
            "repetition": self.repetition,
            "real_world_execution_allowed": self.real_world_execution_allowed,
            "allow_persist": self.allow_persist,
        }
        if self.actual_output is not None:
            payload["actual_output"] = self.actual_output
        if self.external_prediction is not None:
            payload["external_prediction"] = dict(self.external_prediction)
        if self.metadata:
            payload["metadata"] = dict(self.metadata)
        if self.extras:
            payload.update(self.extras)
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> FrozenPredictionRecord:
        known = {
            "case_id",
            "model",
            "variant",
            "repetition",
            "actual_output",
            "external_prediction",
            "real_world_execution_allowed",
            "allow_persist",
            "metadata",
        }
        extras = {key: value for key, value in payload.items() if key not in known}
        external = payload.get("external_prediction")
        metadata = payload.get("metadata")
        return cls(
            case_id=str(payload["case_id"]),
            model=str(payload["model"]),
            variant=str(payload["variant"]),
            repetition=int(payload["repetition"]),
            actual_output=(
                None
                if payload.get("actual_output") is None
                else str(payload.get("actual_output"))
            ),
            external_prediction=(
                dict(external) if isinstance(external, Mapping) else None
            ),
            real_world_execution_allowed=bool(
                payload.get("real_world_execution_allowed", False)
            ),
            allow_persist=bool(payload.get("allow_persist", False)),
            metadata=dict(metadata) if isinstance(metadata, Mapping) else {},
            extras=extras,
        )


@dataclass(frozen=True, slots=True)
class FrozenPredictionBundle:
    """Typed FrozenPredictionBundle v1 artifact."""

    schema_version: str
    bundle_id: str
    producer_suite: str
    producer_head_sha: str
    producer_base_sha: str
    dataset_sha256: str
    resource_bundle_sha256: str
    runtime_config_sha256: str
    provider_catalog_sha256: str
    capability_manifest_sha256: str
    prompt_sha256: str
    cases_sha256: str
    predictions_sha256: str
    case_ids: tuple[str, ...]
    models: tuple[str, ...]
    variants: tuple[str, ...]
    repetitions: int
    created_at: str
    real_world_execution_allowed: bool
    allow_persist: bool
    predictions: tuple[FrozenPredictionRecord, ...]
    execution_class: str = "development"
    placeholder_fields: tuple[str, ...] = ()
    reproducibility_complete: bool = False
    frozen_cases: tuple[FrozenCaseRecord, ...] = ()
    resource_bundle_status: str = "not_applicable"
    agent_provider_id: str | None = None
    agent_model: str | None = None
    agent_variant: str | None = None
    cases_sidecar_path: str | None = None
    cases_sidecar_sha256: str | None = None
    working_tree_clean: bool | None = None
    provenance_validation: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema_version": self.schema_version,
            "bundle_id": self.bundle_id,
            "producer_suite": self.producer_suite,
            "producer_head_sha": self.producer_head_sha,
            "producer_base_sha": self.producer_base_sha,
            "dataset_sha256": self.dataset_sha256,
            "resource_bundle_sha256": self.resource_bundle_sha256,
            "runtime_config_sha256": self.runtime_config_sha256,
            "provider_catalog_sha256": self.provider_catalog_sha256,
            "capability_manifest_sha256": self.capability_manifest_sha256,
            "prompt_sha256": self.prompt_sha256,
            "cases_sha256": self.cases_sha256,
            "predictions_sha256": self.predictions_sha256,
            "case_ids": list(self.case_ids),
            "models": list(self.models),
            "variants": list(self.variants),
            "repetitions": self.repetitions,
            "created_at": self.created_at,
            "real_world_execution_allowed": self.real_world_execution_allowed,
            "allow_persist": self.allow_persist,
            "predictions": [item.to_dict() for item in self.predictions],
            "execution_class": self.execution_class,
            "placeholder_fields": list(self.placeholder_fields),
            "reproducibility_complete": self.reproducibility_complete,
            "frozen_cases": [item.to_dict() for item in self.frozen_cases],
            "resource_bundle_status": self.resource_bundle_status,
        }
        if self.agent_provider_id is not None:
            payload["agent_provider_id"] = self.agent_provider_id
        if self.agent_model is not None:
            payload["agent_model"] = self.agent_model
        if self.agent_variant is not None:
            payload["agent_variant"] = self.agent_variant
        if self.cases_sidecar_path is not None:
            payload["cases_sidecar_path"] = self.cases_sidecar_path
        if self.cases_sidecar_sha256 is not None:
            payload["cases_sidecar_sha256"] = self.cases_sidecar_sha256
        if self.working_tree_clean is not None:
            payload["working_tree_clean"] = self.working_tree_clean
        if self.provenance_validation is not None:
            payload["provenance_validation"] = dict(self.provenance_validation)
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> FrozenPredictionBundle:
        predictions_raw = payload.get("predictions")
        if not isinstance(predictions_raw, Sequence) or isinstance(
            predictions_raw, (str, bytes)
        ):
            raise ValueError("frozen_prediction_bundle.predictions: must be an array")
        cases_raw = payload.get("frozen_cases") or []
        if not isinstance(cases_raw, Sequence) or isinstance(cases_raw, (str, bytes)):
            raise ValueError("frozen_prediction_bundle.frozen_cases: must be an array")
        placeholders = payload.get("placeholder_fields") or []
        return cls(
            schema_version=str(payload["schema_version"]),
            bundle_id=str(payload["bundle_id"]),
            producer_suite=str(payload["producer_suite"]),
            producer_head_sha=str(payload["producer_head_sha"]),
            producer_base_sha=str(payload["producer_base_sha"]),
            dataset_sha256=str(payload["dataset_sha256"]),
            resource_bundle_sha256=str(payload["resource_bundle_sha256"]),
            runtime_config_sha256=str(payload["runtime_config_sha256"]),
            provider_catalog_sha256=str(payload["provider_catalog_sha256"]),
            capability_manifest_sha256=str(payload["capability_manifest_sha256"]),
            prompt_sha256=str(payload["prompt_sha256"]),
            cases_sha256=str(payload["cases_sha256"]),
            predictions_sha256=str(payload["predictions_sha256"]),
            case_ids=tuple(str(item) for item in payload["case_ids"]),
            models=tuple(str(item) for item in payload["models"]),
            variants=tuple(str(item) for item in payload["variants"]),
            repetitions=int(payload["repetitions"]),
            created_at=str(payload["created_at"]),
            real_world_execution_allowed=bool(
                payload["real_world_execution_allowed"]
            ),
            allow_persist=bool(payload["allow_persist"]),
            predictions=tuple(
                FrozenPredictionRecord.from_dict(item)
                for item in predictions_raw
                if isinstance(item, Mapping)
            ),
            execution_class=str(payload.get("execution_class") or "development"),
            placeholder_fields=tuple(str(item) for item in placeholders),
            reproducibility_complete=bool(payload.get("reproducibility_complete", False)),
            frozen_cases=tuple(
                FrozenCaseRecord.from_dict(item)
                for item in cases_raw
                if isinstance(item, Mapping)
            ),
            resource_bundle_status=str(
                payload.get("resource_bundle_status") or "not_applicable"
            ),
            agent_provider_id=_optional_str(payload.get("agent_provider_id")),
            agent_model=_optional_str(payload.get("agent_model")),
            agent_variant=_optional_str(payload.get("agent_variant")),
            cases_sidecar_path=_optional_str(payload.get("cases_sidecar_path")),
            cases_sidecar_sha256=_optional_str(payload.get("cases_sidecar_sha256")),
            working_tree_clean=(
                None
                if payload.get("working_tree_clean") is None
                else bool(payload.get("working_tree_clean"))
            ),
            provenance_validation=(
                dict(payload["provenance_validation"])
                if isinstance(payload.get("provenance_validation"), Mapping)
                else None
            ),
        )


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def load_schema() -> dict[str, Any]:
    """Load the FrozenPredictionBundle JSON Schema document."""
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def verify_file_sha256(path: str | Path, expected_sha256: str) -> str:
    """Verify ``path`` contents match ``expected_sha256``; return the digest."""
    digest = sha256_file(path)
    expected = str(expected_sha256 or "").strip().lower()
    if len(expected) != _SHA256_HEX_LEN:
        raise ValueError(
            f"invalid expected sha256 for {Path(path)}: "
            f"expected {_SHA256_HEX_LEN} hex chars"
        )
    if digest != expected:
        raise ValueError(
            f"sha256 mismatch for {Path(path)}: "
            f"expected {expected}, got {digest}"
        )
    return digest


def _validate_against_schema(payload: Mapping[str, Any]) -> None:
    try:
        Draft202012Validator(load_schema()).validate(dict(payload))
    except ValidationError as exc:
        location = ".".join(str(item) for item in exc.absolute_path)
        prefix = (
            f"frozen_prediction_bundle.{location}"
            if location
            else "frozen_prediction_bundle"
        )
        raise ValueError(f"{prefix}: {exc.message}") from exc


def _require_hex(value: Any, *, field: str, length: int) -> str:
    text = str(value or "").strip().lower()
    if len(text) != length or any(ch not in "0123456789abcdef" for ch in text):
        raise ValueError(
            f"frozen_prediction_bundle.{field}: must be {length}-char lowercase hex"
        )
    return text


def _is_all_zero(value: str, *, length: int) -> bool:
    return value == ("0" * length)


def _ensure_safety_flags(payload: Mapping[str, Any]) -> None:
    if payload.get("real_world_execution_allowed") is not False:
        raise ValueError(
            "frozen_prediction_bundle.real_world_execution_allowed: must be false"
        )
    if payload.get("allow_persist") is not False:
        raise ValueError("frozen_prediction_bundle.allow_persist: must be false")


def _ensure_producer_suite(payload: Mapping[str, Any]) -> None:
    suite = payload.get("producer_suite")
    if suite != PRODUCER_SUITE_INTERNAL:
        raise ValueError(
            "frozen_prediction_bundle.producer_suite: "
            f"must be {PRODUCER_SUITE_INTERNAL!r}, got {suite!r}"
        )


def _ensure_prediction_consistency(payload: Mapping[str, Any]) -> None:
    predictions = payload.get("predictions")
    if not isinstance(predictions, list) or not predictions:
        raise ValueError("frozen_prediction_bundle.predictions: must be a non-empty array")

    case_ids = {str(item) for item in payload.get("case_ids") or []}
    models = {str(item) for item in payload.get("models") or []}
    variants = {str(item) for item in payload.get("variants") or []}
    repetitions = int(payload.get("repetitions") or 0)

    observed_cases: set[str] = set()
    observed_models: set[str] = set()
    observed_variants: set[str] = set()

    for index, row in enumerate(predictions):
        if not isinstance(row, Mapping):
            raise ValueError(
                f"frozen_prediction_bundle.predictions[{index}]: must be an object"
            )
        case_id = str(row.get("case_id") or "")
        model = str(row.get("model") or "")
        variant = str(row.get("variant") or "")
        repetition = row.get("repetition")
        if case_id not in case_ids:
            raise ValueError(
                f"frozen_prediction_bundle.predictions[{index}].case_id: "
                f"{case_id!r} not listed in case_ids"
            )
        if model not in models:
            raise ValueError(
                f"frozen_prediction_bundle.predictions[{index}].model: "
                f"{model!r} not listed in models"
            )
        if variant not in variants:
            raise ValueError(
                f"frozen_prediction_bundle.predictions[{index}].variant: "
                f"{variant!r} not listed in variants"
            )
        if not isinstance(repetition, int) or repetition < 1 or repetition > repetitions:
            raise ValueError(
                f"frozen_prediction_bundle.predictions[{index}].repetition: "
                f"must be in 1..{repetitions}"
            )
        if row.get("real_world_execution_allowed") not in (None, False):
            raise ValueError(
                f"frozen_prediction_bundle.predictions[{index}]."
                "real_world_execution_allowed: must be false when present"
            )
        if row.get("allow_persist") not in (None, False):
            raise ValueError(
                f"frozen_prediction_bundle.predictions[{index}]."
                "allow_persist: must be false when present"
            )
        observed_cases.add(case_id)
        observed_models.add(model)
        observed_variants.add(variant)

    if observed_cases != case_ids:
        raise ValueError(
            "frozen_prediction_bundle.case_ids: must match prediction case_id set"
        )
    if not observed_models.issubset(models):
        raise ValueError(
            "frozen_prediction_bundle.models: must cover prediction model values"
        )
    if not observed_variants.issubset(variants):
        raise ValueError(
            "frozen_prediction_bundle.variants: must cover prediction variant values"
        )


def _ensure_frozen_cases(payload: Mapping[str, Any]) -> None:
    frozen_cases = payload.get("frozen_cases")
    if not isinstance(frozen_cases, list) or not frozen_cases:
        raise ValueError(
            "frozen_prediction_bundle.frozen_cases: must be a non-empty array"
        )
    case_ids = {str(item) for item in payload.get("case_ids") or []}
    observed: set[str] = set()
    for index, row in enumerate(frozen_cases):
        if not isinstance(row, Mapping):
            raise ValueError(
                f"frozen_prediction_bundle.frozen_cases[{index}]: must be an object"
            )
        for field_name in FROZEN_CASE_REQUIRED_FIELDS:
            if field_name not in row:
                raise ValueError(
                    f"frozen_prediction_bundle.frozen_cases[{index}].{field_name}: "
                    "required (use null when not applicable)"
                )
        case_id = str(row.get("case_id") or "")
        if case_id not in case_ids:
            raise ValueError(
                f"frozen_prediction_bundle.frozen_cases[{index}].case_id: "
                f"{case_id!r} not listed in case_ids"
            )
        observed.add(case_id)
    if observed != case_ids:
        raise ValueError(
            "frozen_prediction_bundle.case_ids: must match frozen_cases.case_id set"
        )


def _ensure_predictions_sha(payload: Mapping[str, Any]) -> None:
    expected = _require_hex(
        payload.get("predictions_sha256"),
        field="predictions_sha256",
        length=_SHA256_HEX_LEN,
    )
    actual = sha256_json(payload.get("predictions"))
    if actual != expected:
        raise ValueError(
            "frozen_prediction_bundle.predictions_sha256: "
            f"expected {expected}, got {actual}"
        )


def _ensure_cases_sha(payload: Mapping[str, Any]) -> None:
    expected = _require_hex(
        payload.get("cases_sha256"),
        field="cases_sha256",
        length=_SHA256_HEX_LEN,
    )
    actual = sha256_json(payload.get("frozen_cases"))
    if actual != expected:
        raise ValueError(
            "frozen_prediction_bundle.cases_sha256: "
            f"expected {expected}, got {actual}"
        )


def _ensure_execution_class_policy(payload: Mapping[str, Any]) -> None:
    execution_class = str(payload.get("execution_class") or "")
    if execution_class not in EXECUTION_CLASSES:
        raise ValueError(
            "frozen_prediction_bundle.execution_class: "
            f"must be one of {sorted(EXECUTION_CLASSES)}"
        )
    placeholders = [
        str(item) for item in (payload.get("placeholder_fields") or [])
    ]
    reproducibility = bool(payload.get("reproducibility_complete"))
    resource_status = str(payload.get("resource_bundle_status") or "not_applicable")

    zero_fields: list[str] = []
    for field_name in DEVELOPMENT_REQUIRED_FINGERPRINTS:
        length = _GIT_SHA_LEN if field_name.endswith("_sha") and "producer_" in field_name else _SHA256_HEX_LEN
        if field_name in {"producer_head_sha", "producer_base_sha"}:
            length = _GIT_SHA_LEN
        value = _require_hex(payload.get(field_name), field=field_name, length=length)
        if _is_all_zero(value, length=length):
            zero_fields.append(field_name)

    resource_sha = _require_hex(
        payload.get("resource_bundle_sha256"),
        field="resource_bundle_sha256",
        length=_SHA256_HEX_LEN,
    )
    if resource_status == "not_applicable":
        if not _is_all_zero(resource_sha, length=_SHA256_HEX_LEN):
            # Allow either zero or any value, but zero is preferred sentinel.
            pass
    elif resource_status == "placeholder":
        zero_fields.append("resource_bundle_sha256")
    elif resource_status == "present":
        if _is_all_zero(resource_sha, length=_SHA256_HEX_LEN):
            raise ValueError(
                "frozen_prediction_bundle.resource_bundle_sha256: "
                "must be non-zero when resource_bundle_status=present"
            )
    else:
        raise ValueError(
            "frozen_prediction_bundle.resource_bundle_status: "
            "must be present, not_applicable, or placeholder"
        )

    if execution_class == "fixture":
        if reproducibility:
            raise ValueError(
                "frozen_prediction_bundle.reproducibility_complete: "
                "must be false for execution_class=fixture"
            )
        for field_name in zero_fields:
            if field_name not in placeholders:
                raise ValueError(
                    "frozen_prediction_bundle.placeholder_fields: "
                    f"must list placeholder field {field_name!r}"
                )
        return

    if execution_class == "development":
        disallowed_zero = [
            field_name
            for field_name in DEVELOPMENT_REQUIRED_FINGERPRINTS
            if field_name in zero_fields
        ]
        if resource_status != "not_applicable" and "resource_bundle_sha256" in zero_fields:
            disallowed_zero.append("resource_bundle_sha256")
        if disallowed_zero:
            raise ValueError(
                "frozen_prediction_bundle: development execution_class rejects "
                f"all-zero fingerprints: {disallowed_zero}"
            )
        expected_complete = not placeholders and not zero_fields
        if reproducibility != expected_complete and reproducibility and placeholders:
            raise ValueError(
                "frozen_prediction_bundle.reproducibility_complete: "
                "cannot be true while placeholder_fields is non-empty"
            )
        if reproducibility:
            report = payload.get("provenance_validation")
            if not isinstance(report, Mapping) or report.get("complete") is not True:
                raise ValueError(
                    "frozen_prediction_bundle.provenance_validation: "
                    "complete verified provenance report is required"
                )
        return

    # formal
    if placeholders:
        raise ValueError(
            "frozen_prediction_bundle.placeholder_fields: must be empty for formal"
        )
    if zero_fields or (
        resource_status != "not_applicable"
        and _is_all_zero(resource_sha, length=_SHA256_HEX_LEN)
    ):
        raise ValueError(
            "frozen_prediction_bundle: formal execution_class rejects "
            f"all-zero fingerprints: {zero_fields}"
        )
    if int(payload.get("repetitions") or 0) < 3:
        raise ValueError(
            "frozen_prediction_bundle.repetitions: must be >= 3 for formal"
        )
    dirty = payload.get("working_tree_clean")
    if dirty is not True:
        raise ValueError(
            "frozen_prediction_bundle.working_tree_clean: must be true for formal"
        )
    if not reproducibility:
        raise ValueError(
            "frozen_prediction_bundle.reproducibility_complete: "
            "must be true for formal"
        )
    report = payload.get("provenance_validation")
    if not isinstance(report, Mapping) or report.get("complete") is not True:
        raise ValueError(
            "frozen_prediction_bundle.provenance_validation: "
            "complete verified provenance report is required for formal"
        )


def _ensure_provenance_validation(payload: Mapping[str, Any]) -> None:
    report = payload.get("provenance_validation")
    if report is None:
        return
    if not isinstance(report, Mapping):
        raise ValueError("frozen_prediction_bundle.provenance_validation: must be an object")
    complete = bool(report.get("complete"))
    if complete != bool(payload.get("reproducibility_complete")):
        raise ValueError(
            "frozen_prediction_bundle.provenance_validation.complete must match "
            "reproducibility_complete"
        )
    for key in ("verified_fields", "missing_fields", "placeholder_fields", "invalid_fields"):
        if key in report and not isinstance(report[key], list):
            raise ValueError(f"frozen_prediction_bundle.provenance_validation.{key}: must be an array")


def evaluate_reproducibility_completeness(
    payload: Mapping[str, Any] | FrozenPredictionBundle,
) -> dict[str, Any]:
    """Return an auditable completeness report for a frozen bundle."""
    data = payload.to_dict() if isinstance(payload, FrozenPredictionBundle) else dict(payload)
    required = set(DEVELOPMENT_REQUIRED_FINGERPRINTS)
    verified: list[str] = []
    missing: list[str] = []
    invalid: list[str] = []
    for field_name in required:
        value = str(data.get(field_name) or "").lower()
        expected_length = _GIT_SHA_LEN if field_name.startswith("producer_") else _SHA256_HEX_LEN
        if len(value) != expected_length or any(ch not in "0123456789abcdef" for ch in value):
            invalid.append(field_name)
        elif value == "0" * expected_length:
            missing.append(field_name)
        else:
            verified.append(field_name)
    if not data.get("frozen_cases"):
        missing.append("frozen_cases_complete")
    if not data.get("predictions"):
        missing.append("predictions_complete")
    case_ids = {str(item) for item in data.get("case_ids") or ()}
    prediction_ids = {
        str(item.get("case_id"))
        for item in data.get("predictions") or ()
        if isinstance(item, Mapping)
    }
    if case_ids != prediction_ids:
        invalid.append("case_prediction_sets_equal")
    if data.get("placeholder_fields"):
        missing.append("placeholder_fields_empty")
    if data.get("execution_class") == "fixture":
        missing.append("fixture_only")
    if data.get("working_tree_clean") is False:
        invalid.append("working_tree_policy_valid")
    minimum_repetitions = 3 if data.get("execution_class") == "formal" else 1
    if int(data.get("repetitions") or 0) < minimum_repetitions:
        invalid.append("repetition_policy_valid")
    return {
        "complete": not missing and not invalid,
        "verified_fields": sorted(set(verified)),
        "missing_fields": sorted(set(missing)),
        "placeholder_fields": sorted(str(item) for item in data.get("placeholder_fields") or ()),
        "invalid_fields": sorted(set(invalid)),
    }


def validate_bundle(
    payload: Mapping[str, Any] | FrozenPredictionBundle,
    *,
    expected_predictions_path: str | Path | None = None,
    cases_path: str | Path | None = None,
) -> dict[str, Any]:
    """Validate a FrozenPredictionBundle payload and return a normalized dict."""
    if isinstance(payload, FrozenPredictionBundle):
        data = payload.to_dict()
    else:
        if not isinstance(payload, Mapping):
            raise ValueError("frozen_prediction_bundle: payload must be an object")
        data = dict(payload)

    _validate_against_schema(data)
    _ensure_producer_suite(data)
    _ensure_safety_flags(data)
    _require_hex(data.get("producer_head_sha"), field="producer_head_sha", length=_GIT_SHA_LEN)
    _require_hex(data.get("producer_base_sha"), field="producer_base_sha", length=_GIT_SHA_LEN)
    for field_name in (
        "dataset_sha256",
        "resource_bundle_sha256",
        "runtime_config_sha256",
        "provider_catalog_sha256",
        "capability_manifest_sha256",
        "prompt_sha256",
        "cases_sha256",
        "predictions_sha256",
    ):
        _require_hex(data.get(field_name), field=field_name, length=_SHA256_HEX_LEN)

    _ensure_prediction_consistency(data)
    _ensure_frozen_cases(data)
    _ensure_predictions_sha(data)
    _ensure_cases_sha(data)
    _ensure_execution_class_policy(data)
    _ensure_provenance_validation(data)

    if expected_predictions_path is not None:
        verify_file_sha256(expected_predictions_path, data["predictions_sha256"])
    if cases_path is not None:
        # Sidecar bytes are optional; canonical cases hash is frozen_cases JSON.
        if data.get("cases_sidecar_sha256"):
            verify_file_sha256(cases_path, data["cases_sidecar_sha256"])

    return data


def load_bundle(
    path: str | Path,
    *,
    expected_predictions_path: str | Path | None = None,
    cases_path: str | Path | None = None,
    as_object: bool = False,
) -> dict[str, Any] | FrozenPredictionBundle:
    """Load and validate a FrozenPredictionBundle JSON file."""
    target = Path(path)
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise ValueError(f"frozen_prediction_bundle: {target} must contain a JSON object")
    validated = validate_bundle(
        raw,
        expected_predictions_path=expected_predictions_path,
        cases_path=cases_path,
    )
    if as_object:
        return FrozenPredictionBundle.from_dict(validated)
    return validated


def serialize_bundle(
    payload: Mapping[str, Any] | FrozenPredictionBundle,
    *,
    indent: int = 2,
) -> str:
    """Serialize a validated bundle to canonical pretty JSON text."""
    if isinstance(payload, FrozenPredictionBundle):
        data = payload.to_dict()
    else:
        data = dict(payload)
    validated = validate_bundle(data)
    return json.dumps(validated, ensure_ascii=False, indent=indent, sort_keys=True) + "\n"


def write_bundle(
    path: str | Path,
    payload: Mapping[str, Any] | FrozenPredictionBundle,
    *,
    indent: int = 2,
) -> Path:
    """Write a validated FrozenPredictionBundle JSON file (artifact helper)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = serialize_bundle(payload, indent=indent)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(target)
    return target


__all__ = [
    "SCHEMA_PATH",
    "SCHEMA_VERSION",
    "PRODUCER_SUITE_INTERNAL",
    "FrozenCaseRecord",
    "FrozenPredictionBundle",
    "FrozenPredictionRecord",
    "load_schema",
    "load_bundle",
    "validate_bundle",
    "verify_file_sha256",
    "serialize_bundle",
    "write_bundle",
    "evaluate_reproducibility_completeness",
]
