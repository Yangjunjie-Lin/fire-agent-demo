from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from fire_agent_demo.evaluation.resource_experiments.checkpointing import (
    ResumeMismatchError,
    build_resume_fingerprints,
    validate_resume_fingerprints,
)
from fire_agent_demo.evaluation.resource_experiments.config import load_experiment_config
from fire_agent_demo.evaluation.resource_experiments.performance import (
    build_performance_summary,
    percentile,
)
from fire_agent_demo.evaluation.resource_experiments.scheduling import (
    case_shard_index,
    run_indexed,
    select_shard,
)


FIXTURES = Path(__file__).resolve().parent / "fixtures"
TINY_CASES = FIXTURES / "tiny_cases.jsonl"
REPO_ROOT = Path(__file__).resolve().parents[3]


def test_sharding_is_stable_and_partitioned() -> None:
    cases = [
        {"case_id": "A"},
        {"case_id": "B"},
        {"case_id": "C"},
        {"case_id": "D"},
        {"case_id": "E"},
    ]
    shard_count = 3
    first = {
        i: [c["case_id"] for c in select_shard(cases, shard_count=shard_count, shard_index=i)]
        for i in range(shard_count)
    }
    second = {
        i: [c["case_id"] for c in select_shard(cases, shard_count=shard_count, shard_index=i)]
        for i in range(shard_count)
    }
    assert first == second
    all_ids = sorted(cid for ids in first.values() for cid in ids)
    assert all_ids == sorted(c["case_id"] for c in cases)
    for case in cases:
        idx = case_shard_index(case["case_id"], shard_count)
        assert case["case_id"] in first[idx]


def test_workers_preserve_input_order() -> None:
    import time

    items = list(range(8))

    def slow_square(index: int, value: int) -> tuple[int, int]:
        # Later indices finish first; order must still be preserved.
        time.sleep(0.01 * (8 - value))
        return index, value * value

    one = run_indexed(items, slow_square, workers=1, preserve_order=True)
    two = run_indexed(items, slow_square, workers=2, preserve_order=True)
    assert [row[0] for row in one] == list(range(8))
    assert [row[0] for row in two] == list(range(8))
    assert [row[1] for row in one] == [row[1] for row in two]


def test_resume_rejects_sha_mismatch() -> None:
    previous = build_resume_fingerprints(
        experiment_config_sha256="aaa",
        resource_bundle_sha256="bbb",
        runtime_config_sha256="ccc",
        dataset_sha256="ddd",
        method="full_system",
        input_llm_mode="off",
        agent_llm_mode="off",
        shard_count=1,
        shard_index=0,
    )
    current = dict(previous)
    current["resource_bundle_sha256"] = "CHANGED"
    with pytest.raises(ResumeMismatchError, match="resource_bundle_sha256"):
        validate_resume_fingerprints(previous, current)


def test_performance_percentiles_ordered() -> None:
    values = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0]
    p50 = percentile(values, 50)
    p95 = percentile(values, 95)
    p99 = percentile(values, 99)
    assert p50 <= p95 <= p99
    summary = build_performance_summary(
        case_count=10,
        success_count=10,
        failure_count=0,
        wall_clock_seconds=2.0,
        formal_latencies_ms=values,
        warmup_latencies_ms=[1.0, 2.0],
    )
    assert summary["latency_ms"]["p50"] <= summary["latency_ms"]["p95"]
    assert summary["latency_ms"]["p95"] <= summary["latency_ms"]["p99"]
    assert summary["throughput_cases_per_second"] == 5.0


def test_warmup_excluded_from_formal_latency() -> None:
    summary = build_performance_summary(
        case_count=3,
        success_count=3,
        failure_count=0,
        wall_clock_seconds=1.0,
        formal_latencies_ms=[100.0, 200.0, 300.0],
        warmup_latencies_ms=[9999.0, 8888.0],
    )
    assert summary["latency_ms"]["max"] == 300.0
    assert summary["warmup_latency_ms"]["max"] == 9999.0
    assert 9999.0 not in [
        summary["latency_ms"]["p50"],
        summary["latency_ms"]["p95"],
        summary["latency_ms"]["p99"],
    ]


def test_max_cases_smoke(tmp_path: Path) -> None:
    assert TINY_CASES.is_file()
    config_path = tmp_path / "exp.yaml"
    payload = {
        "schema_version": "fireagent-resource-experiment-v1",
        "experiment_id": "resource_smoke_v1",
        "experiment_type": "resource_benchmark",
        "cases": {
            "path": str(TINY_CASES.relative_to(REPO_ROOT)).replace("\\", "/"),
            "split": "seed_curated",
            "evaluate": True,
        },
        "resource_config": "configs/resources/default_v1.yaml",
        "runtime_config": "configs/runtime/default_v1.yaml",
        "execution": {
            "method": "full_system",
            "input_llm_mode": "off",
            "agent_llm_mode": "off",
            "workers": 1,
            "shard_count": 1,
            "shard_index": 0,
            "resume": False,
            "checkpoint_every": 2,
            "warmup_cases": 1,
            "repetitions": 1,
            "preserve_input_order": True,
            "fail_fast": False,
            "max_failures": 20,
        },
        "output": {"root": str(tmp_path / "out").replace("\\", "/")},
    }
    config_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    experiment = load_experiment_config(config_path, max_cases=3, workers=1)
    from fire_agent_demo.evaluation.resource_experiments.runner import (
        run_resource_experiment,
    )

    result = run_resource_experiment(experiment, run_id="smoke1")
    run_dir = Path(result["run_dir"])
    assert result["resource_reload_count"] == 0
    assert result["case_count"] == 3
    assert result["formal_case_count"] == 2  # 1 warmup excluded from formal count set
    assert result["manifest"]["formal_eligible"] is False
    assert result["manifest"]["git_clean_at_start"] in {True, False}
    expected = [
        "experiment_config.resolved.yaml",
        "experiment_manifest.json",
        "resource_manifest.json",
        "runtime_config.resolved.yaml",
        "predictions.jsonl",
        "evaluations.json",
        "case_metrics.jsonl",
        "performance.json",
        "failures.jsonl",
        "run_state.json",
        "environment.json",
        "summary.md",
    ]
    for name in expected:
        assert (run_dir / name).is_file(), name
    preds = [
        json.loads(line)
        for line in (run_dir / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    # Input order preserved among successful predictions.
    case_order = [
        json.loads(line)["case_id"]
        for line in TINY_CASES.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ][:3]
    pred_ids = [row["case_id"] for row in preds]
    assert pred_ids == [cid for cid in case_order if cid in pred_ids]
    perf = json.loads((run_dir / "performance.json").read_text(encoding="utf-8"))
    assert perf["resource_reload_count"] == 0
    assert perf["latency_ms"]["p50"] <= perf["latency_ms"]["p95"] <= perf["latency_ms"]["p99"]


def test_api_mode_forces_workers_one(tmp_path: Path) -> None:
    config_path = tmp_path / "api.yaml"
    payload = {
        "schema_version": "fireagent-resource-experiment-v1",
        "experiment_id": "api_force_workers",
        "cases": {
            "path": "benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl",
            "split": "seed_curated",
            "evaluate": False,
        },
        "resource_config": "configs/resources/default_v1.yaml",
        "runtime_config": "configs/runtime/default_v1.yaml",
        "execution": {
            "method": "full_system",
            "input_llm_mode": "api",
            "agent_llm_mode": "off",
            "workers": 4,
            "shard_count": 1,
            "shard_index": 0,
            "resume": True,
            "checkpoint_every": 100,
            "warmup_cases": 0,
            "repetitions": 1,
            "preserve_input_order": True,
            "fail_fast": False,
            "max_failures": 20,
        },
        "output": {"root": "outputs/resource_experiments"},
    }
    config_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    forced = load_experiment_config(config_path, workers=4, allow_api_concurrency=False)
    assert forced.workers == 1
    allowed = load_experiment_config(config_path, workers=4, allow_api_concurrency=True)
    assert allowed.workers == 4


def test_resource_ablation_filters_in_memory() -> None:
    from fire_agent_demo.evaluation.resource_experiments.config import (
        RESOURCE_ABLATION_PRESETS,
        resolve_disabled_resources,
    )
    from fire_agent_demo.evaluation.resource_experiments.runner import (
        apply_resource_ablation,
    )
    from fire_agent_demo.resources import load_resource_bundle

    disabled = resolve_disabled_resources(
        experiment_type="resource_ablation",
        resource_ablation_id="resource_no_4a",
        disabled_resources=None,
    )
    assert disabled == RESOURCE_ABLATION_PRESETS["resource_no_4a"]
    bundle = load_resource_bundle(REPO_ROOT / "configs/resources/default_v1.yaml")
    filtered, suppress_dynamic = apply_resource_ablation(bundle, disabled)
    assert suppress_dynamic is False
    assert filtered.rule_records == []
    assert len(filtered.evidence_chunks) == len(bundle.evidence_chunks)
    assert filtered.rule_records is not bundle.rule_records
