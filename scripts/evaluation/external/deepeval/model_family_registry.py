"""Explicit registry-based model-family resolution for Judge bias reporting."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping

import yaml

from scripts.evaluation.external.deepeval._bootstrap import REPO_ROOT

DEFAULT_REGISTRY = REPO_ROOT / "configs" / "providers" / "model_family_registry_v1.yaml"


def load_model_family_registry(path: str | Path = DEFAULT_REGISTRY) -> dict[str, Any]:
    payload = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("model-family registry must be a YAML object")
    if payload.get("schema_version") != "model-family-registry-v1":
        raise ValueError("unsupported model-family registry schema")
    return payload


def resolve_model_family(
    model_id: str,
    registry: Mapping[str, Any] | str | Path | None = None,
) -> dict[str, Any]:
    requested = str(model_id or "")
    if registry is None or isinstance(registry, (str, Path)):
        payload = load_model_family_registry(registry or DEFAULT_REGISTRY)
    else:
        payload = dict(registry)
    matches: list[tuple[str, str]] = []
    families = payload.get("families") or {}
    if not isinstance(families, Mapping):
        raise ValueError("model-family registry families must be an object")
    for name, raw in families.items():
        rule = raw if isinstance(raw, Mapping) else {}
        family = str(rule.get("model_family") or name)
        exact_ids = tuple(rule.get("model_ids") or rule.get("exact_model_ids") or ())
        prefixes = tuple(rule.get("model_id_prefixes") or ())
        patterns = tuple(rule.get("model_id_patterns") or ())
        if requested in {str(item) for item in exact_ids}:
            matches.append((family, f"{name}:exact:{requested}"))
        for prefix in prefixes:
            if requested.startswith(str(prefix)):
                matches.append((family, f"{name}:prefix:{prefix}"))
        for pattern in patterns:
            if re.fullmatch(str(pattern), requested):
                matches.append((family, f"{name}:pattern:{pattern}"))
    unique_families = sorted({family for family, _ in matches})
    unique_rules = sorted({rule for _, rule in matches})
    if len(unique_families) == 1:
        return {
            "requested_model": requested,
            "resolved_family": unique_families[0],
            "resolution_status": "resolved",
            "matched_rule": unique_rules[0] if len(unique_rules) == 1 else unique_rules,
        }
    if len(unique_families) > 1:
        return {
            "requested_model": requested,
            "resolved_family": None,
            "resolution_status": "ambiguous",
            "matched_rule": unique_rules,
        }
    return {
        "requested_model": requested,
        "resolved_family": None,
        "resolution_status": "unknown",
        "matched_rule": None,
    }


def compare_model_families(
    agent_model: str,
    judge_model: str,
    registry: Mapping[str, Any] | str | Path | None = None,
) -> dict[str, Any]:
    agent = resolve_model_family(agent_model, registry)
    judge = resolve_model_family(judge_model, registry)
    comparable = (
        agent["resolution_status"] == "resolved"
        and judge["resolution_status"] == "resolved"
    )
    same_family = (
        agent["resolved_family"] == judge["resolved_family"]
        if comparable
        else None
    )
    return {
        "agent_model_family": agent["resolved_family"],
        "judge_model_family": judge["resolved_family"],
        "agent_model_family_resolution": agent,
        "judge_model_family_resolution": judge,
        "same_model_exact": str(agent_model) == str(judge_model),
        "same_model_family": same_family,
        "same_model_family_bias_risk": same_family,
    }


__all__ = [
    "DEFAULT_REGISTRY",
    "compare_model_families",
    "load_model_family_registry",
    "resolve_model_family",
]

