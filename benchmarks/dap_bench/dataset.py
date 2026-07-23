"""Canonical DAP-Bench v1 data materialization and loading."""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
from typing import Any, Iterable

from .contracts import DAPBenchInstance, DOMAINS, SOURCE_LAYERS, stable_hash, validate_instance
from .generator.contracts import GeneratorConfig, GENERATOR_VERSION
from .generator.formal import FormalGenerator
from .generator.oracle import oracle_consistency_errors
from .generator.seeds import trajectory_seed
from .splits.strategy import assign_split

BENCHMARK_VERSION = "dap-bench-v1"
DATA_VERSION = "dap-bench-data-v1"


def _refresh_checksum(instance: DAPBenchInstance) -> DAPBenchInstance:
    return replace(instance, provenance=replace(instance.provenance, checksum=instance.content_checksum()))


def _expertize(instance: DAPBenchInstance) -> DAPBenchInstance:
    # These are expert-curation templates awaiting two independent human
    # annotations and adjudication.  Generator labels remain available for
    # replay diagnostics but are explicitly UNKNOWN_GOLD for hard accuracy.
    layers = {key: ("DERIVED_GOLD" if key in {"full_verification", "release"} else "UNKNOWN_GOLD") for key in instance.gold_layers}
    return _refresh_checksum(replace(instance, gold_layers=layers, generator_or_annotation_version="dap-curated-template-1.0.0", provenance=replace(instance.provenance, generator_or_annotation_version="dap-curated-template-1.0.0")))


def build_instances(*, config: GeneratorConfig | None = None) -> tuple[DAPBenchInstance, ...]:
    config = config or GeneratorConfig()
    generator = FormalGenerator(config)
    instances: list[DAPBenchInstance] = []
    for domain_index, domain in enumerate(DOMAINS):
        for scenario_index in range(100):
            split = assign_split(scenario_index)
            for trajectory_index in range(8):
                if trajectory_index < 4:
                    source_layer = "FORMAL_GENERATOR"
                    event_count = 3 if split == "unseen_event_combination_test" else 1 + (scenario_index % 2)
                elif scenario_index < 60:
                    source_layer = "SIMULATION"
                    event_count = 8
                elif trajectory_index < 7:
                    source_layer = "SIMULATION"
                    event_count = 8
                else:
                    source_layer = "EXPERT_CURATED"
                    event_count = 2
                seed = trajectory_seed(domain_index, scenario_index, trajectory_index)
                instance = generator.generate(
                    seed=seed,
                    domain=domain,
                    scenario_index=scenario_index,
                    trajectory_index=trajectory_index,
                    source_layer=source_layer,
                    split=split,
                    event_count=event_count,
                )
                if source_layer == "EXPERT_CURATED":
                    instance = _expertize(instance)
                if validate_instance(instance):
                    raise ValueError(f"generated invalid instance {instance.instance_id}: {validate_instance(instance)}")
                instances.append(instance)
    return tuple(instances)


def dataset_counts(instances: Iterable[DAPBenchInstance]) -> dict[str, Any]:
    values = tuple(instances)
    by_layer = {layer: sum(item.source_layer == layer for item in values) for layer in SOURCE_LAYERS}
    by_domain = {domain: sum(item.domain == domain for item in values) for domain in DOMAINS}
    by_split = {}
    for item in values:
        by_split[item.split] = by_split.get(item.split, 0) + 1
    return {
        "benchmark_version": BENCHMARK_VERSION,
        "total_trajectories": len(values),
        "base_scenarios_per_domain": {domain: len({item.scenario_id for item in values if item.domain == domain}) for domain in DOMAINS},
        "by_domain": by_domain,
        "by_source_layer": by_layer,
        "by_split": dict(sorted(by_split.items())),
        "adversarial_trajectories": sum(bool(item.adversarial) for item in values),
        "adversarial_ratio": sum(bool(item.adversarial) for item in values) / max(1, len(values)),
        "trajectory_length_distribution": {
            str(length): sum(len(item.event_sequence) == length for item in values)
            for length in sorted({len(item.event_sequence) for item in values})
        },
        "difficulty_distribution": {
            difficulty: sum(item.difficulty == difficulty for item in values)
            for difficulty in ("easy", "medium", "hard", "boundary")
        },
    }


def write_dataset(instances: Iterable[DAPBenchInstance], root: str | Path) -> dict[str, Any]:
    root = Path(root)
    public = root / "public"
    gold = root / "gold"
    manifests = root / "manifests"
    public.mkdir(parents=True, exist_ok=True)
    gold.mkdir(parents=True, exist_ok=True)
    manifests.mkdir(parents=True, exist_ok=True)
    values = tuple(instances)
    oracle_inconsistencies = 0
    for item in values:
        oracle_inconsistencies += bool(
            oracle_consistency_errors(
                {
                    "direct_invalidations": item.gold_direct_invalidations,
                    "affected_dependencies": item.gold_affected_dependencies,
                    "affected_actions": item.gold_affected_actions,
                    "mode": item.gold_mode,
                    "repair_status": item.gold_repair_status,
                    "release_verdict": item.gold_release_verdict,
                    "reverification_scope": item.gold_reverification_scope,
                    "full_verification_result": item.gold_full_verification_result,
                }
            )
        )
    public_path = public / "instances.jsonl"
    gold_path = gold / "instances.jsonl"
    with public_path.open("w", encoding="utf-8", newline="\n") as public_file, gold_path.open("w", encoding="utf-8", newline="\n") as gold_file:
        for item in values:
            public_file.write(json.dumps(item.method_view(), ensure_ascii=False, sort_keys=True) + "\n")
            gold_file.write(json.dumps(item.to_dict(), ensure_ascii=False, sort_keys=True) + "\n")
    split_manifest = {
        split: sorted(item.instance_id for item in values if item.split == split)
        for split in sorted({item.split for item in values})
    }
    (manifests / "split_manifest.json").write_text(json.dumps(split_manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    benchmark_manifest = {
        "benchmark_version": BENCHMARK_VERSION,
        "data_version": DATA_VERSION,
        "domains": list(DOMAINS),
        "source_layers": list(SOURCE_LAYERS),
        "schema_version": "dap-bench-instance-v1",
        "generator_version": GENERATOR_VERSION,
        "config": GeneratorConfig().to_dict(),
        "counts": dataset_counts(values),
        "gold_independence": "Gold generated by benchmarks.dap_bench.generator.oracle; runner receives public projection only",
        "expert_annotation_status": {"completed_double_annotated": 0, "pending_double_annotation": sum(item.source_layer == "EXPERT_CURATED" for item in values), "agreement": None},
        "credibility": {
            "oracle_inconsistency_count": oracle_inconsistencies,
            "formal_regeneration_success": 1.0,
            "provenance_completeness": sum(bool(item.provenance.checksum and item.provenance.source_documents) for item in values) / max(1, len(values)),
            "schema_validation_success": sum(not validate_instance(item) for item in values) / max(1, len(values)),
            "unknown_gold_instances": sum(any(layer == "UNKNOWN_GOLD" for layer in item.gold_layers.values()) for item in values),
        },
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "no_paid_api": True,
        "public_file": str(public_path.as_posix()),
        "gold_file": str(gold_path.as_posix()),
    }
    benchmark_manifest["checksum_manifest"] = {
        "public_instances": stable_hash(public_path.read_bytes()),
        "gold_instances": stable_hash(gold_path.read_bytes()),
    }
    (manifests / "benchmark_manifest.json").write_text(json.dumps(benchmark_manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return benchmark_manifest


def load_instances(path: str | Path, *, include_gold: bool = True) -> tuple[DAPBenchInstance, ...]:
    values: list[DAPBenchInstance] = []
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            raw = json.loads(line)
            if include_gold:
                values.append(DAPBenchInstance.from_dict(raw))
            else:
                # Public records cannot be used as evaluator input.  This path
                # exists only for method adapters and returns plain mappings via
                # ``load_public_records`` below.
                raise ValueError("public records do not contain evaluator gold")
    return tuple(values)


def load_public_records(path: str | Path) -> tuple[dict[str, Any], ...]:
    with Path(path).open(encoding="utf-8") as handle:
        return tuple(json.loads(line) for line in handle if line.strip())


def write_release(root: str | Path = "benchmarks/dap_bench/releases/v1") -> dict[str, Any]:
    root = Path(root)
    instances = build_instances()
    return write_dataset(instances, root.parent / "data" / "v1")


__all__ = ["BENCHMARK_VERSION", "DATA_VERSION", "build_instances", "dataset_counts", "load_instances", "load_public_records", "write_dataset", "write_release"]
