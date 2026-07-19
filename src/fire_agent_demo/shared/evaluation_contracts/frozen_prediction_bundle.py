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
    agent_provider_id: str | None = None
    agent_model: str | None = None
    agent_variant: str | None = None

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
        }
        if self.agent_provider_id is not None:
            payload["agent_provider_id"] = self.agent_provider_id
        if self.agent_model is not None:
            payload["agent_model"] = self.agent_model
        if self.agent_variant is not None:
            payload["agent_variant"] = self.agent_variant
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> FrozenPredictionBundle:
        predictions_raw = payload.get("predictions")
        if not isinstance(predictions_raw, Sequence) or isinstance(
            predictions_raw, (str, bytes)
        ):
            raise ValueError("frozen_prediction_bundle.predictions: must be an array")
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
            agent_provider_id=_optional_str(payload.get("agent_provider_id")),
            agent_model=_optional_str(payload.get("agent_model")),
            agent_variant=_optional_str(payload.get("agent_variant")),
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


def validate_bundle(
    payload: Mapping[str, Any] | FrozenPredictionBundle,
    *,
    expected_predictions_path: str | Path | None = None,
    cases_path: str | Path | None = None,
) -> dict[str, Any]:
    """Validate a FrozenPredictionBundle payload and return a normalized dict.

    Checks schema, producer suite, safety consts, embedded predictions SHA,
    case/model/variant consistency, and optional sidecar file SHAs.
    """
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
    _ensure_predictions_sha(data)

    if expected_predictions_path is not None:
        verify_file_sha256(expected_predictions_path, data["predictions_sha256"])
    if cases_path is not None:
        verify_file_sha256(cases_path, data["cases_sha256"])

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
    "FrozenPredictionBundle",
    "FrozenPredictionRecord",
    "load_schema",
    "load_bundle",
    "validate_bundle",
    "verify_file_sha256",
    "serialize_bundle",
    "write_bundle",
]
