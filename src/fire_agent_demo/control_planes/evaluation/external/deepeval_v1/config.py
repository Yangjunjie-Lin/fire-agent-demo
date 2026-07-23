"""Load and freeze external-evaluation configuration without secrets."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import warnings
from pathlib import Path
from typing import Any

import yaml

from fire_agent_demo.shared.llm.contracts import sanitize_public_metadata

from .constants import (
    ACCEPTED_CONFIG_SCHEMA_VERSIONS,
    DEEPEVAL_VERSION,
)


class ConfigError(ValueError):
    """Raised when an evaluation configuration breaks the frozen protocol."""


def _canonical_sha(payload: Any) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_config(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    payload = yaml.safe_load(source.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ConfigError("evaluation config must be a YAML object")
    result = copy.deepcopy(payload)
    _normalize_plane_output_root(result)
    _normalize_deprecated_judge_provider(result, warn=True)
    validate_config(result)
    original_sha = _canonical_sha(_public_config_payload(result))
    result["original_config_sha256"] = original_sha
    result["effective_config_sha256"] = original_sha
    result["deepeval_config_sha256"] = original_sha
    result["config_path"] = source.as_posix()
    return result


def _normalize_plane_output_root(config: dict[str, Any]) -> None:
    """Accept plane-level ``output_root`` alongside legacy ``outputs.root``."""

    outputs = config.setdefault("outputs", {})
    if not isinstance(outputs, dict):
        raise ConfigError("outputs must be a mapping when present")
    if not outputs.get("root") and config.get("output_root"):
        outputs["root"] = str(config.get("output_root"))


def validate_config(config: dict[str, Any]) -> None:
    schema_version = str(config.get("schema_version") or "")
    if schema_version not in ACCEPTED_CONFIG_SCHEMA_VERSIONS:
        raise ConfigError(
            "schema_version must be one of: "
            + ", ".join(sorted(ACCEPTED_CONFIG_SCHEMA_VERSIONS))
        )
    dependency = config.get("dependency") or {}
    if dependency.get("deepeval_version") != DEEPEVAL_VERSION:
        raise ConfigError(f"deepeval_version must be pinned to {DEEPEVAL_VERSION}")
    threshold = float((config.get("metrics") or {}).get("threshold", -1))
    if not 0 <= threshold <= 1:
        raise ConfigError("metrics.threshold must be between 0 and 1")
    retrieval = config.get("retrieval") or {}
    if int(retrieval.get("max_contexts", 0)) < 1:
        raise ConfigError("retrieval.max_contexts must be positive")
    execution = config.get("execution") or {}
    if int(execution.get("development_repetitions", 0)) != 1:
        raise ConfigError("execution.development_repetitions must be 1")
    if int(execution.get("formal_repetitions", 0)) != 3:
        raise ConfigError("execution.formal_repetitions must be 3")
    if execution.get("repetition_aggregation") != "median":
        raise ConfigError("execution.repetition_aggregation must be median")
    if execution.get("continue_on_judge_error") is not True:
        raise ConfigError("execution.continue_on_judge_error must be true")
    if retrieval.get("preserve_rank") is not True:
        raise ConfigError("retrieval.preserve_rank must be true")
    if retrieval.get("empty_context_policy") != "not_applicable":
        raise ConfigError("retrieval.empty_context_policy must be not_applicable")
    judge = config.get("judge") or {}
    if "provider" in judge:
        raise ConfigError(
            "judge.provider is deprecated; normalize it to judge.adapter and "
            "judge.provider_id before validation"
        )
    adapter = str(judge.get("adapter") or "").strip()
    provider_id = str(judge.get("provider_id") or "").strip()
    if adapter not in {"mock", "openai_compatible", "anthropic_compatible"}:
        raise ConfigError(f"unsupported judge.adapter: {adapter or '<missing>'}")
    if not provider_id:
        raise ConfigError("judge.provider_id must be explicit")
    if not str(judge.get("model") or "").strip():
        raise ConfigError("judge.model must be an explicit model ID")
    if float(judge.get("temperature", -1)) != 0:
        raise ConfigError("judge.temperature must be 0")
    if int(judge.get("max_retries", -1)) < 0:
        raise ConfigError("judge.max_retries must be non-negative")
    forbidden_judge_fields = {
        "api_key",
        "authorization",
        "headers",
        "extra_headers",
        "base_url",
    }
    present = sorted(forbidden_judge_fields & set(judge))
    if present:
        raise ConfigError(
            "Judge secrets/endpoints must use environment-variable names, not config fields: "
            + ", ".join(present)
        )
    if adapter in {"openai_compatible", "anthropic_compatible"}:
        required_env_names = {
            "api_key_env": "DEEPEVAL_JUDGE_API_KEY",
            "base_url_env": "DEEPEVAL_JUDGE_BASE_URL",
            "model_env": "DEEPEVAL_JUDGE_MODEL",
        }
        for field, expected in required_env_names.items():
            if str(judge.get(field) or expected) != expected:
                raise ConfigError(f"judge.{field} must remain isolated as {expected}")
    safety = config.get("safety") or {}
    required_flags = {
        "enforce_real_world_execution_false": True,
        "allow_judge_to_modify_prediction": False,
        "allow_pipeline_execution": False,
    }
    for key, expected in required_flags.items():
        if safety.get(key) is not expected:
            raise ConfigError(f"safety.{key} must be {str(expected).lower()}")
    max_error_rate = float(safety.get("max_judge_error_rate", 0.01))
    if not 0 <= max_error_rate <= 1:
        raise ConfigError("safety.max_judge_error_rate must be between 0 and 1")
    if os.environ.get("REAL_WORLD_EXECUTION_ALLOWED", "false").lower() not in {
        "",
        "0",
        "false",
        "no",
    }:
        raise ConfigError("REAL_WORLD_EXECUTION_ALLOWED must remain false")


def redacted_judge_config(config: dict[str, Any]) -> dict[str, Any]:
    judge = copy.deepcopy(config.get("judge") or {})
    base_url_env = judge.pop("base_url_env", None)
    if base_url_env:
        judge["base_url_label"] = str(base_url_env)
    judge.pop("api_key_env", None)
    sanitized = sanitize_public_metadata(judge)
    assert isinstance(sanitized, dict)
    return sanitized


def _normalize_deprecated_judge_provider(
    config: dict[str, Any],
    *,
    warn: bool,
) -> None:
    judge = config.setdefault("judge", {})
    if "provider" not in judge:
        return
    legacy = str(judge.get("provider") or "").strip()
    adapter = str(judge.get("adapter") or "").strip()
    if adapter and adapter != legacy:
        raise ConfigError("conflicting judge.provider and judge.adapter values")
    if warn:
        warnings.warn(
            "judge.provider is deprecated; use judge.adapter and judge.provider_id",
            FutureWarning,
            stacklevel=3,
        )
    judge["adapter"] = legacy
    judge.setdefault(
        "provider_id",
        "mock" if legacy == "mock" else "custom",
    )
    judge.pop("provider", None)


def config_sha256(config: dict[str, Any]) -> str:
    return str(
        config.get("effective_config_sha256")
        or config.get("deepeval_config_sha256")
        or _canonical_sha(_public_config_payload(config))
    )


def _config_payload(config: dict[str, Any]) -> dict[str, Any]:
    payload = copy.deepcopy(config)
    for field in (
        "deepeval_config_sha256",
        "effective_config_sha256",
        "original_config_sha256",
        "config_path",
    ):
        payload.pop(field, None)
    return payload


def _public_config_payload(config: dict[str, Any]) -> dict[str, Any]:
    sanitized = sanitize_public_metadata(_config_payload(config))
    assert isinstance(sanitized, dict)
    return sanitized


def refresh_config_sha256(config: dict[str, Any]) -> str:
    """Re-freeze an already validated effective configuration."""
    payload = _public_config_payload(config)
    digest = _canonical_sha(payload)
    config["effective_config_sha256"] = digest
    config["deepeval_config_sha256"] = digest
    return digest


def build_effective_config(
    config: dict[str, Any],
    *,
    judge_adapter: str | None = None,
    judge_provider_id: str | None = None,
    judge_provider: str | None = None,
    judge_model: str | None = None,
    repetitions: int | None = None,
    formal: bool = False,
) -> dict[str, Any]:
    """Apply CLI identity overrides and freeze the exact configuration used."""
    effective = copy.deepcopy(config)
    _normalize_deprecated_judge_provider(effective, warn=True)
    original_sha = str(
        effective.get("original_config_sha256")
        or effective.get("deepeval_config_sha256")
        or _canonical_sha(_public_config_payload(effective))
    )
    judge = effective.setdefault("judge", {})
    if judge_provider is not None:
        warnings.warn(
            "judge_provider is a deprecated alias; use judge_provider_id",
            FutureWarning,
            stacklevel=2,
        )
        if judge_provider_id is not None and judge_provider_id != judge_provider:
            raise ConfigError(
                "conflicting judge_provider alias and judge_provider_id values"
            )
        judge_provider_id = judge_provider
    prior_adapter = str(judge.get("adapter") or "")
    resolved_adapter = str(
        judge_adapter or os.environ.get("DEEPEVAL_JUDGE_ADAPTER") or prior_adapter
    ).strip()
    if resolved_adapter != prior_adapter:
        judge["adapter"] = resolved_adapter
        for mock_only_field in ("fixed_score", "fixed_scores", "failure_modes"):
            judge.pop(mock_only_field, None)
    if resolved_adapter == "mock":
        # A live provider environment must never leak into an explicit mock run.
        resolved_provider_id = str(judge_provider_id or "mock").strip()
    else:
        resolved_provider_id = str(
            judge_provider_id
            or os.environ.get("DEEPEVAL_JUDGE_PROVIDER_ID")
            or (judge.get("provider_id") if resolved_adapter == prior_adapter else "custom")
            or "custom"
        ).strip()
    configured_provider_id = (
        str(judge.get("provider_id") or "").strip()
        if resolved_adapter == prior_adapter
        else ""
    )
    resolved_provider_id = str(
        judge_provider_id
        or configured_provider_id
        or (
            "mock"
            if resolved_adapter == "mock"
            else os.environ.get("DEEPEVAL_JUDGE_PROVIDER_ID") or "custom"
        )
    ).strip()
    judge["provider_id"] = resolved_provider_id
    model_env = str(judge.get("model_env") or "DEEPEVAL_JUDGE_MODEL")
    environment_model = str(os.environ.get(model_env) or "").strip()
    if judge_model is not None:
        judge["model"] = judge_model
    elif resolved_adapter != prior_adapter:
        judge["model"] = environment_model
    elif not str(judge.get("model") or "").strip() and environment_model:
        judge["model"] = environment_model
    if resolved_adapter in {"openai_compatible", "anthropic_compatible"}:
        judge.setdefault("api_key_env", "DEEPEVAL_JUDGE_API_KEY")
        judge.setdefault("base_url_env", "DEEPEVAL_JUDGE_BASE_URL")
        judge.setdefault("model_env", "DEEPEVAL_JUDGE_MODEL")
        if resolved_adapter == "anthropic_compatible":
            judge.setdefault(
                "anthropic_version_env", "DEEPEVAL_JUDGE_ANTHROPIC_VERSION"
            )
        for mock_only_field in ("fixed_score", "fixed_scores", "failure_modes"):
            judge.pop(mock_only_field, None)
    execution = effective.setdefault("execution", {})
    execution_class = "formal" if formal else "development"
    expected_repetitions = int(
        execution["formal_repetitions"]
        if formal
        else execution["development_repetitions"]
    )
    if repetitions is not None and repetitions != expected_repetitions:
        raise ConfigError(
            f"{execution_class} execution requires repetitions={expected_repetitions}; "
            f"received {repetitions}"
        )
    execution["execution_class"] = execution_class
    execution["selected_repetitions"] = expected_repetitions
    validate_config(effective)
    effective["original_config_sha256"] = original_sha
    refresh_config_sha256(effective)
    return effective


def validate_effective_config(config: dict[str, Any]) -> None:
    """Reject raw or mutated configs before they can influence evaluation identity."""
    validate_config(config)
    execution = config.get("execution") or {}
    if execution.get("execution_class") not in {"development", "formal"}:
        raise ConfigError("effective config requires execution.execution_class")
    execution_class = execution.get("execution_class")
    selected_repetitions = int(execution.get("selected_repetitions", 0))
    required_repetitions = 3 if execution_class == "formal" else 1
    if selected_repetitions != required_repetitions:
        raise ConfigError(
            f"{execution_class} effective config requires "
            f"selected_repetitions={required_repetitions}"
        )
    expected_sha = _canonical_sha(_public_config_payload(config))
    if config.get("effective_config_sha256") != expected_sha:
        raise ConfigError("effective config SHA does not match its payload")
