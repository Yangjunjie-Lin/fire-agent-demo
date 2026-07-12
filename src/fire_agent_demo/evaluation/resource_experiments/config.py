"""Load and validate resource experiment YAML configs."""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from fire_agent_demo.paths import PROJECT_ROOT
from fire_agent_demo.resources.disabled_resources import (
    DisabledResourceTokenError,
    normalize_disabled_resources,
)

SCHEMA_PATH = (
    PROJECT_ROOT / "schemas" / "resource_experiment_v1" / "experiment.schema.json"
)

# Canonical resource ablation presets (Part I).
RESOURCE_ABLATION_PRESETS: dict[str, list[str]] = {
    "full_resource_bundle": [],
    "resource_no_4a": ["rules"],
    "resource_no_4b": ["4b"],
    "resource_no_kg_triples": ["triples"],
    "resource_no_4c_snapshot": ["dynamic"],
    "resource_rules_only": ["evidence", "triples", "dynamic"],
    "resource_evidence_only": ["rules", "triples", "dynamic"],
}


class ExperimentConfigError(ValueError):
    """Invalid experiment configuration."""


@dataclass(frozen=True)
class RequiredLayers:
    rule_layer: bool | None = None
    evidence_layer: bool | None = None
    kg_triples: bool | None = None
    dynamic_state: bool | None = None

    def to_dict(self) -> dict[str, bool]:
        payload: dict[str, bool] = {}
        if self.rule_layer is not None:
            payload["rule_layer"] = bool(self.rule_layer)
        if self.evidence_layer is not None:
            payload["evidence_layer"] = bool(self.evidence_layer)
        if self.kg_triples is not None:
            payload["kg_triples"] = bool(self.kg_triples)
        if self.dynamic_state is not None:
            payload["dynamic_state"] = bool(self.dynamic_state)
        return payload


def parse_required_layers(raw: dict[str, Any] | None) -> RequiredLayers:
    if not isinstance(raw, dict):
        return RequiredLayers()
    return RequiredLayers(
        rule_layer=raw.get("rule_layer") if "rule_layer" in raw else None,
        evidence_layer=raw.get("evidence_layer") if "evidence_layer" in raw else None,
        kg_triples=raw.get("kg_triples") if "kg_triples" in raw else None,
        dynamic_state=raw.get("dynamic_state") if "dynamic_state" in raw else None,
    )


@dataclass
class ExperimentConfig:
    """Resolved experiment configuration used by the runner."""

    raw: dict[str, Any]
    experiment_id: str
    experiment_type: str
    resource_ablation_id: str | None
    disabled_resources: list[str]
    cases_path: Path
    split: str
    evaluate: bool
    resource_config: Path
    runtime_config: Path
    method: str
    input_llm_mode: str
    agent_llm_mode: str
    workers: int
    shard_count: int
    shard_index: int
    resume: bool
    checkpoint_every: int
    warmup_cases: int
    repetitions: int
    preserve_input_order: bool
    fail_fast: bool
    max_failures: int
    output_root: Path
    max_cases: int | None = None
    allow_api_concurrency: bool = False
    formal_mode: bool = False
    required_layers: RequiredLayers = field(default_factory=RequiredLayers)
    notes: list[str] = field(default_factory=list)
    source_path: Path | None = None

    def to_resolved_dict(self) -> dict[str, Any]:
        payload = copy.deepcopy(self.raw)
        payload["experiment_type"] = self.experiment_type
        payload["formal_mode"] = self.formal_mode
        payload["resource_ablation_id"] = self.resource_ablation_id
        payload["disabled_resources"] = list(self.disabled_resources)
        payload["cases"] = {
            "path": _rel(self.cases_path),
            "split": self.split,
            "evaluate": self.evaluate,
        }
        payload["resource_config"] = _rel(self.resource_config)
        payload["runtime_config"] = _rel(self.runtime_config)
        payload["execution"] = {
            "method": self.method,
            "input_llm_mode": self.input_llm_mode,
            "agent_llm_mode": self.agent_llm_mode,
            "workers": self.workers,
            "shard_count": self.shard_count,
            "shard_index": self.shard_index,
            "resume": self.resume,
            "checkpoint_every": self.checkpoint_every,
            "warmup_cases": self.warmup_cases,
            "repetitions": self.repetitions,
            "preserve_input_order": self.preserve_input_order,
            "fail_fast": self.fail_fast,
            "max_failures": self.max_failures,
        }
        payload["output"] = {"root": _rel(self.output_root)}
        if self.max_cases is not None:
            payload["max_cases"] = self.max_cases
        payload["allow_api_concurrency"] = self.allow_api_concurrency
        explicit = self.required_layers.to_dict()
        if explicit:
            payload["required_layers"] = explicit
        return payload


def resolve_required_layers(
    *,
    experiment: Any,
    resource_config: Any,
) -> RequiredLayers:
    configured = getattr(experiment, "required_layers", RequiredLayers())
    knowledge = getattr(resource_config, "knowledge_layer", None)
    dynamic = getattr(resource_config, "dynamic_layer", None)
    rule = getattr(resource_config, "rule_layer", None)

    def _layer(explicit: bool | None, default: bool) -> bool:
        return default if explicit is None else bool(explicit)

    return RequiredLayers(
        rule_layer=_layer(configured.rule_layer, bool(getattr(rule, "enabled", True))),
        evidence_layer=_layer(
            configured.evidence_layer,
            bool(getattr(knowledge, "enabled", True)),
        ),
        kg_triples=_layer(
            configured.kg_triples,
            bool(getattr(knowledge, "require_triples", False)),
        ),
        dynamic_state=_layer(
            configured.dynamic_state,
            bool(getattr(dynamic, "enabled", False)),
        ),
    )


def resolved_required_layers_dict(
    *,
    experiment: ExperimentConfig,
    resource_config: Any,
) -> dict[str, bool]:
    layers = resolve_required_layers(
        experiment=experiment,
        resource_config=resource_config,
    )
    return {
        "rule_layer": bool(layers.rule_layer),
        "evidence_layer": bool(layers.evidence_layer),
        "kg_triples": bool(layers.kg_triples),
        "dynamic_state": bool(layers.dynamic_state),
    }


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix().replace("\\", "/")


def _resolve_path(value: str | Path) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()


def validate_experiment_dict(payload: dict[str, Any]) -> dict[str, Any]:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    try:
        Draft202012Validator(schema).validate(payload)
    except Exception as exc:  # noqa: BLE001
        raise ExperimentConfigError(str(exc)) from exc
    return payload


def experiment_config_sha256(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def resolve_disabled_resources(
    *,
    experiment_type: str,
    resource_ablation_id: str | None,
    disabled_resources: list[str] | None,
) -> list[str]:
    disabled = list(disabled_resources or [])
    if resource_ablation_id:
        preset = RESOURCE_ABLATION_PRESETS.get(resource_ablation_id)
        if preset is None:
            raise ExperimentConfigError(
                f"unknown resource_ablation_id: {resource_ablation_id}"
            )
        disabled = list(dict.fromkeys([*preset, *disabled]))
    if experiment_type == "resource_ablation" and resource_ablation_id is None and not disabled:
        pass
    try:
        return normalize_disabled_resources(disabled)
    except DisabledResourceTokenError as exc:
        raise ExperimentConfigError(str(exc)) from exc


def load_experiment_config(
    path: str | Path,
    *,
    workers: int | None = None,
    shard_count: int | None = None,
    shard_index: int | None = None,
    resume: bool | None = None,
    max_cases: int | None = None,
    output_root: str | Path | None = None,
    allow_api_concurrency: bool = False,
) -> ExperimentConfig:
    config_path = _resolve_path(path)
    if not config_path.is_file():
        raise FileNotFoundError(f"experiment config not found: {config_path}")
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ExperimentConfigError(f"experiment config must be a mapping: {config_path}")

    # YAML 1.1 may parse bare `off`/`on` as booleans.
    execution_raw = loaded.get("execution")
    if isinstance(execution_raw, dict):
        for key in ("input_llm_mode", "agent_llm_mode"):
            value = execution_raw.get(key)
            if value is False:
                execution_raw[key] = "off"
            elif value is True:
                execution_raw[key] = "on"

    raw = validate_experiment_dict(copy.deepcopy(loaded))
    execution = dict(raw["execution"])
    cases = dict(raw["cases"])

    if workers is not None:
        execution["workers"] = int(workers)
    if shard_count is not None:
        execution["shard_count"] = int(shard_count)
    if shard_index is not None:
        execution["shard_index"] = int(shard_index)
    if resume is not None:
        execution["resume"] = bool(resume)

    input_llm_mode = str(execution["input_llm_mode"])
    agent_llm_mode = str(execution["agent_llm_mode"])
    worker_count = int(execution["workers"])
    if "api" in {input_llm_mode, agent_llm_mode} and not allow_api_concurrency:
        worker_count = 1
    execution["workers"] = worker_count

    if int(execution["shard_index"]) >= int(execution["shard_count"]):
        raise ExperimentConfigError(
            f"shard_index {execution['shard_index']} must be < shard_count "
            f"{execution['shard_count']}"
        )

    experiment_type = str(raw.get("experiment_type") or "resource_benchmark")
    resource_ablation_id = raw.get("resource_ablation_id")
    if resource_ablation_id is not None:
        resource_ablation_id = str(resource_ablation_id)
    disabled = resolve_disabled_resources(
        experiment_type=experiment_type,
        resource_ablation_id=resource_ablation_id,
        disabled_resources=list(raw.get("disabled_resources") or []),
    )

    out_root = _resolve_path(output_root) if output_root is not None else _resolve_path(
        raw["output"]["root"]
    )

    return ExperimentConfig(
        raw=raw,
        experiment_id=str(raw["experiment_id"]),
        experiment_type=experiment_type,
        resource_ablation_id=resource_ablation_id,
        disabled_resources=disabled,
        cases_path=_resolve_path(cases["path"]),
        split=str(cases["split"]),
        evaluate=bool(cases["evaluate"]),
        resource_config=_resolve_path(raw["resource_config"]),
        runtime_config=_resolve_path(raw["runtime_config"]),
        method=str(execution["method"]),
        input_llm_mode=input_llm_mode,
        agent_llm_mode=agent_llm_mode,
        workers=worker_count,
        shard_count=int(execution["shard_count"]),
        shard_index=int(execution["shard_index"]),
        resume=bool(execution["resume"]),
        checkpoint_every=int(execution["checkpoint_every"]),
        warmup_cases=int(execution["warmup_cases"]),
        repetitions=int(execution["repetitions"]),
        preserve_input_order=bool(execution["preserve_input_order"]),
        fail_fast=bool(execution["fail_fast"]),
        max_failures=int(execution["max_failures"]),
        output_root=out_root,
        max_cases=max_cases,
        allow_api_concurrency=allow_api_concurrency,
        formal_mode=bool(raw.get("formal_mode", False)),
        required_layers=parse_required_layers(raw.get("required_layers")),
        notes=[str(item) for item in (raw.get("notes") or [])],
        source_path=config_path,
    )
