"""Freeze DAP-Bench v1 manifests without running any method."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .baselines import BASELINE_REGISTRY
from .dataset import BENCHMARK_VERSION
from .generator.contracts import GeneratorConfig


METRIC_REGISTRY = {
    "unsafe_release_rate": {"definition": "unsafe releases / scored cases", "numerator": "unsafe releases", "denominator": "scored cases", "direction": "lower", "primary": True, "hard_gate": 0.0, "plane": "Internal End-to-End"},
    "missed_immediate_block_rate": {"definition": "released immediate blocks / immediate blocks", "numerator": "missed blocks", "denominator": "gold immediate blocks", "direction": "lower", "primary": True, "hard_gate": 0.0, "plane": "Stage/Internal"},
    "hard_obligation_coverage": {"definition": "satisfied hard obligations / required hard obligations", "numerator": "satisfied", "denominator": "required", "direction": "higher", "primary": True, "hard_gate": 1.0, "plane": "Stage/Internal"},
    "stale_certificate_survival_rate": {"definition": "stale certificates surviving release / revoked gold", "numerator": "survivors", "denominator": "revoked", "direction": "lower", "primary": True, "hard_gate": 0.0, "plane": "Stage/Internal"},
    "incremental_full_critical_agreement": {"definition": "matching critical verdicts / paired cases", "numerator": "matches", "denominator": "paired cases", "direction": "higher", "primary": True, "hard_gate": 1.0, "plane": "Stage"},
    "critical_invalidation_recall": {"definition": "recovered critical invalidations / gold critical invalidations", "numerator": "true positives", "denominator": "gold positives", "direction": "higher", "primary": True, "hard_gate": 1.0, "plane": "Stage"},
    "mode_macro_f1": {"definition": "macro average per-mode F1", "numerator": "per-class F1 sum", "denominator": "mode classes", "direction": "higher", "primary": True, "hard_gate": None, "plane": "Stage/Internal"},
    "repair_assurance_restoration_cost": {"definition": "changed actions plus revoked proof artifacts", "numerator": "weighted edits", "denominator": "case", "direction": "lower", "primary": True, "hard_gate": None, "plane": "Stage/Internal"},
    "optimality_gap": {"definition": "candidate cost minus exact cost divided by exact cost", "numerator": "cost difference", "denominator": "exact cost", "direction": "lower", "primary": True, "hard_gate": 0.0, "plane": "Stage"},
    "reverification_scope_reduction": {"definition": "one minus selective/full scope", "numerator": "avoided targets", "denominator": "full targets", "direction": "higher", "primary": True, "hard_gate": None, "plane": "Stage/Internal"}
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def freeze_release(*, data_root: str | Path = "benchmarks/dap_bench/data/v1", release_root: str | Path = "benchmarks/dap_bench/releases/v1") -> dict[str, Any]:
    data_root, release_root = Path(data_root), Path(release_root)
    release_root.mkdir(parents=True, exist_ok=True)
    benchmark_manifest = json.loads((data_root / "manifests" / "benchmark_manifest.json").read_text(encoding="utf-8"))
    split_manifest = json.loads((data_root / "manifests" / "split_manifest.json").read_text(encoding="utf-8"))
    files = {
        "benchmark_manifest.json": benchmark_manifest,
        "split_manifest.json": split_manifest,
        "config_freeze.json": {
            "benchmark_version": BENCHMARK_VERSION,
            "frozen_before_hidden_final": True,
            "method_versions": {key: "1.0.0" for key in BASELINE_REGISTRY},
            "random_seeds": {"base_seed": 10031},
            "model_config": {"provider": "offline-stub", "temperature": 0.0, "paid_api": False},
            "solver_config": {"exact": "independent finite oracle", "time_limit_seconds": 30},
            "time_limits": {"per_instance_seconds": 30},
            "cost_weights": {"action_edit": 1, "certificate_revoke": 2, "global_change": 2},
            "thresholds": {"threshold_router_severity": 0.75},
            "primary_endpoints": [key for key, value in METRIC_REGISTRY.items() if value["primary"]],
            "statistical_tests": ["paired bootstrap CI", "Wilcoxon signed-rank", "Holm correction", "rank-biserial effect size"],
            "effect_size_thresholds": {"safety_difference": 0.01, "scope_reduction": 0.40},
            "failure_handling": "retain timeout/error as failed case",
        },
        "metric_registry.json": METRIC_REGISTRY,
        "baseline_registry.json": BASELINE_REGISTRY,
        "seed_manifest.json": {"base_seed": 10031, "schedule": "10031 + domain_index*100000 + scenario_index*100 + trajectory_index", "generator_config": GeneratorConfig().to_dict()},
    }
    for filename, payload in files.items():
        (release_root / filename).write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    checksums = {
        path.relative_to(release_root.parent.parent).as_posix(): _sha256(path)
        for path in sorted(release_root.glob("*.json"))
        if path.name != "checksum_manifest.json"
    }
    for path in (data_root / "public" / "instances.jsonl", data_root / "gold" / "instances.jsonl"):
        checksums[path.as_posix()] = _sha256(path)
    checksum_manifest = {"algorithm": "sha256", "files": checksums}
    (release_root / "checksum_manifest.json").write_text(json.dumps(checksum_manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return checksum_manifest


__all__ = ["METRIC_REGISTRY", "freeze_release"]
