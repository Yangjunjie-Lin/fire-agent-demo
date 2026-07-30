"""Seed and semantic manifests for generated instances."""

from __future__ import annotations

from typing import Any

from .contracts import GeneratorConfig, GENERATOR_VERSION


def generator_manifest(*, seed: int, domain: str, scenario_index: int, trajectory_index: int, split: str, source_layer: str, config: GeneratorConfig) -> dict[str, Any]:
    return {
        "seed": seed,
        "domain": domain,
        "scenario_index": scenario_index,
        "trajectory_index": trajectory_index,
        "split": split,
        "source_layer": source_layer,
        "generator_version": GENERATOR_VERSION,
        "config": config.to_dict(),
    }


__all__ = ["generator_manifest"]
