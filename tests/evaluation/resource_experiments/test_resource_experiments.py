from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from fire_agent_demo.control_planes.evaluation.resource_experiments.checkpointing import (
    ResumeMismatchError,
    build_resume_fingerprints,
    validate_resume_fingerprints,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.config import load_experiment_config
from fire_agent_demo.control_planes.evaluation.resource_experiments.performance import (
    build_performance_summary,
    percentile,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.scheduling import (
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
        agent_brain_mode="deterministic",
        shard_count=1,
        shard_index=0,
        repetitions=1,
        warmup_cases=0,
    )
    current = dict(previous)
    current["resource_bundle_sha256"] = "CHANGED"
    with pytest.raises(ResumeMismatchError, match="resource_bundle_sha256"):
        validate_resume_fingerprints(previous, current)


def test_resume_rejects_repetition_or_warmup_mismatch() -> None:
    previous = build_resume_fingerprints(
        experiment_config_sha256="aaa",
        resource_bundle_sha256="bbb",
        runtime_config_sha256="ccc",
        dataset_sha256="ddd",
        method="full_system",
        agent_brain_mode="deterministic",
        shard_count=1,
        shard_index=0,
        repetitions=2,
        warmup_cases=3,
    )
    current = dict(previous)
    current["repetitions"] = 1
    with pytest.raises(ResumeMismatchError, match="repetitions"):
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
        wall_clock_seconds=3.0,
        formal_wall_clock_seconds=2.0,
        warmup_wall_clock_seconds=1.0,
        resource_load_latency_ms=12.3456,
        runtime_config_load_latency_ms=1.2,
        dataset_load_latency_ms=3.4,
        formal_gate_latency_ms=5.6,
        artifact_write_latency_ms=7.8,
        formal_latencies_ms=values,
        warmup_latencies_ms=[1.0, 2.0],
    )
    assert summary["latency_ms"]["p50"] <= summary["latency_ms"]["p95"]
    assert summary["latency_ms"]["p95"] <= summary["latency_ms"]["p99"]
    assert summary["wall_clock_seconds"] == 3.0
    assert summary["total_wall_clock_seconds"] == 3.0
    assert summary["formal_wall_clock_seconds"] == 2.0
    assert summary["throughput"]["formal_cases_per_second"] == 5.0
    assert summary["throughput"]["successful_formal_cases_per_second"] == 5.0
    assert summary["throughput"]["total_run_cases_per_second"] == 3.333333
    assert summary["throughput_cases_per_second"] == 5.0
    assert summary["resource_load_latency_ms"] == 12.346
    assert summary["runtime_config_load_latency_ms"] == 1.2
    assert summary["dataset_load_latency_ms"] == 3.4
    assert summary["formal_gate_latency_ms"] == 5.6
    assert summary["artifact_write_latency_ms"] == 7.8


def test_warmup_excluded_from_formal_latency() -> None:
    summary = build_performance_summary(
        case_count=3,
        success_count=3,
        failure_count=0,
        wall_clock_seconds=3.0,
        warmup_wall_clock_seconds=2.0,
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
    assert summary["formal_wall_clock_seconds"] == 1.0
    assert summary["throughput"]["successful_formal_cases_per_second"] == 3.0
    assert summary["throughput"]["total_run_cases_per_second"] == 1.0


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
            "agent_brain_mode": "deterministic",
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
    from fire_agent_demo.control_planes.evaluation.resource_experiments.runner import (
        run_resource_experiment,
    )

    result = run_resource_experiment(experiment, run_id="smoke1")
    run_dir = Path(result["run_dir"])
    assert result["resource_reload_count"] == 0
    assert result["unique_case_count"] == 3
    assert result["formal_case_count"] == 3  # warmup is extra copies, not exclusions
    assert result["warmup_execution_count"] == 1
    assert result["manifest"]["formal_eligible"] is False
    assert result["manifest"]["git_clean_at_start"] in {True, False}
    assert result["manifest"]["parent_resource_bundle_sha256"] is None
    assert result["manifest"]["effective_resource_bundle_sha256"] == result["manifest"][
        "resource_bundle_sha256"
    ]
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
        "warmup_metrics.json",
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
    # Input order preserved among successful predictions; warmup excluded.
    case_order = [
        json.loads(line)["case_id"]
        for line in TINY_CASES.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ][:3]
    pred_ids = [row["case_id"] for row in preds]
    assert pred_ids == [cid for cid in case_order if cid in pred_ids]
    assert len(pred_ids) == 3
    warmup_metrics = json.loads((run_dir / "warmup_metrics.json").read_text(encoding="utf-8"))
    assert warmup_metrics["warmup_execution_count"] == 1
    assert warmup_metrics["discarded_from_formal_scoring"] is True
    perf = json.loads((run_dir / "performance.json").read_text(encoding="utf-8"))
    assert perf["resource_reload_count"] == 0
    assert perf["formal_execution_count"] == 3
    assert perf["unique_case_count"] == 3
    assert perf["repetitions"] == 1
    assert perf["latency_ms"]["p50"] <= perf["latency_ms"]["p95"] <= perf["latency_ms"]["p99"]
    assert perf["total_wall_clock_seconds"] == perf["wall_clock_seconds"]
    assert perf["formal_wall_clock_seconds"] >= 0
    assert perf["throughput"]["formal_cases_per_second"] >= 0
    assert perf["throughput"]["successful_formal_cases_per_second"] >= 0
    assert (
        perf["throughput_cases_per_second"]
        == perf["throughput"]["successful_formal_cases_per_second"]
    )
    run_state = json.loads((run_dir / "run_state.json").read_text(encoding="utf-8"))
    assert "completed_execution_ids" in run_state
    assert "repetitions" in run_state
    assert "warmup_cases" in run_state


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
            "agent_brain_mode": "llm_api",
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
    from fire_agent_demo.control_planes.evaluation.resource_experiments.config import (
        RESOURCE_ABLATION_PRESETS,
        resolve_disabled_resources,
    )
    from fire_agent_demo.control_planes.evaluation.resource_experiments.runner import (
        apply_resource_ablation,
        compute_effective_resource_fingerprint,
    )
    from fire_agent_demo.shared.resources import load_resource_bundle

    disabled = resolve_disabled_resources(
        experiment_type="resource_ablation",
        resource_ablation_id="resource_no_4a",
        disabled_resources=None,
    )
    assert disabled == ["rule_layer"]
    bundle = load_resource_bundle(REPO_ROOT / "configs/resources/default_v1.yaml")
    filtered, suppress_dynamic = apply_resource_ablation(bundle, disabled)
    assert suppress_dynamic is False
    assert filtered.rule_records == []
    assert len(filtered.evidence_chunks) == len(bundle.evidence_chunks)
    assert filtered.rule_records is not bundle.rule_records
    fp = compute_effective_resource_fingerprint(
        parent_bundle=bundle,
        filtered_bundle=filtered,
        suppress_dynamic=suppress_dynamic,
        experiment_type="resource_ablation",
        resource_ablation_id="resource_no_4a",
        disabled_resources=disabled,
    )
    parent_sha = str((bundle.manifest or {}).get("resource_bundle_sha256") or "")
    assert fp.parent_resource_bundle_sha256 == parent_sha
    assert fp.effective_resource_bundle_sha256 != parent_sha
    assert fp.effective_resource_bundle_id.endswith("::resource_no_4a")
    assert fp.effective_rule_count == 0


def _write_tiny_experiment(
    tmp_path: Path,
    *,
    experiment_id: str,
    max_cases: int,
    warmup_cases: int,
    repetitions: int = 1,
    experiment_type: str = "resource_benchmark",
    resource_ablation_id: str | None = None,
    resume: bool = False,
) -> Path:
    config_path = tmp_path / f"{experiment_id}.yaml"
    payload: dict = {
        "schema_version": "fireagent-resource-experiment-v1",
        "experiment_id": experiment_id,
        "experiment_type": experiment_type,
        "cases": {
            "path": str(TINY_CASES.relative_to(REPO_ROOT)).replace("\\", "/"),
            "split": "seed_curated",
            "evaluate": True,
        },
        "resource_config": "configs/resources/default_v1.yaml",
        "runtime_config": "configs/runtime/default_v1.yaml",
        "execution": {
            "method": "full_system",
            "agent_brain_mode": "deterministic",
            "workers": 1,
            "shard_count": 1,
            "shard_index": 0,
            "resume": resume,
            "checkpoint_every": 2,
            "warmup_cases": warmup_cases,
            "repetitions": repetitions,
            "preserve_input_order": True,
            "fail_fast": False,
            "max_failures": 20,
        },
        "output": {"root": str(tmp_path / "out").replace("\\", "/")},
    }
    if resource_ablation_id is not None:
        payload["resource_ablation_id"] = resource_ablation_id
    config_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return config_path


def test_warmup_preserves_full_dataset(tmp_path: Path) -> None:
    from fire_agent_demo.control_planes.evaluation.resource_experiments.runner import (
        build_experiment_work_items,
        run_resource_experiment,
    )

    # Unit: 10 unique cases, warmup 3 → formal still 10.
    fake_cases = [{"case_id": f"C{i:02d}", "gold": {}} for i in range(10)]
    items = build_experiment_work_items(fake_cases, warmup_cases=3, repetitions=1)
    assert sum(1 for item in items if item.phase == "warmup") == 3
    formal = [item for item in items if item.phase == "formal"]
    assert len(formal) == 10
    assert {item.case_id for item in formal} == {f"C{i:02d}" for i in range(10)}

    config_path = _write_tiny_experiment(
        tmp_path,
        experiment_id="warmup_preserve_v1",
        max_cases=4,
        warmup_cases=3,
    )
    experiment = load_experiment_config(config_path, max_cases=4, workers=1)
    result = run_resource_experiment(experiment, run_id="warmup_preserve")
    assert result["unique_case_count"] == 4
    assert result["formal_execution_count"] == 4
    assert result["warmup_execution_count"] == 3


def test_warmup_not_in_predictions(tmp_path: Path) -> None:
    from fire_agent_demo.control_planes.evaluation.resource_experiments.runner import (
        run_resource_experiment,
    )

    config_path = _write_tiny_experiment(
        tmp_path,
        experiment_id="warmup_isolated_v1",
        max_cases=3,
        warmup_cases=2,
    )
    experiment = load_experiment_config(config_path, max_cases=3, workers=1)
    result = run_resource_experiment(experiment, run_id="warmup_isolated")
    run_dir = Path(result["run_dir"])
    preds = [
        json.loads(line)
        for line in (run_dir / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert all(row.get("phase") != "warmup" for row in preds)
    assert all(
        not str(row.get("execution_id") or "").startswith("warmup::") for row in preds
    )
    assert len(preds) == 3
    warmup_metrics = json.loads((run_dir / "warmup_metrics.json").read_text(encoding="utf-8"))
    assert warmup_metrics["warmup_execution_count"] == 2
    case_metrics = [
        json.loads(line)
        for line in (run_dir / "case_metrics.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert all(row.get("phase") != "warmup" for row in case_metrics)


def test_repetition_execution_ids_unique(tmp_path: Path) -> None:
    from fire_agent_demo.control_planes.evaluation.resource_experiments.runner import (
        build_experiment_work_items,
        run_resource_experiment,
    )

    items = build_experiment_work_items(
        [{"case_id": "A"}, {"case_id": "B"}],
        warmup_cases=1,
        repetitions=2,
    )
    execution_ids = [item.execution_id for item in items]
    assert len(execution_ids) == len(set(execution_ids))
    assert "warmup::A::0" in execution_ids
    assert "formal::A::rep_0" in execution_ids
    assert "formal::A::rep_1" in execution_ids
    assert "formal::B::rep_0" in execution_ids
    assert "formal::B::rep_1" in execution_ids

    config_path = _write_tiny_experiment(
        tmp_path,
        experiment_id="rep_identity_v1",
        max_cases=2,
        warmup_cases=0,
        repetitions=2,
    )
    experiment = load_experiment_config(config_path, max_cases=2, workers=1)
    result = run_resource_experiment(experiment, run_id="rep_identity")
    run_dir = Path(result["run_dir"])
    assert (run_dir / "predictions_by_execution.jsonl").is_file()
    assert not (run_dir / "predictions.jsonl").is_file() or (
        run_dir / "predictions.jsonl"
    ).read_text(encoding="utf-8").strip() == ""
    preds = [
        json.loads(line)
        for line in (run_dir / "predictions_by_execution.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    pred_eids = [row["execution_id"] for row in preds]
    assert len(pred_eids) == len(set(pred_eids))
    assert len(pred_eids) == 4
    assert (run_dir / "evaluations_by_repetition.json").is_file()
    assert (run_dir / "evaluations_aggregated.json").is_file()
    perf = json.loads((run_dir / "performance.json").read_text(encoding="utf-8"))
    assert perf["formal_execution_count"] == 4
    assert perf["unique_case_count"] == 2
    assert perf["repetitions"] == 2


def test_ablation_effective_sha_differs() -> None:
    from fire_agent_demo.control_planes.evaluation.resource_experiments.config import (
        resolve_disabled_resources,
    )
    from fire_agent_demo.control_planes.evaluation.resource_experiments.runner import (
        apply_resource_ablation,
        compute_effective_resource_fingerprint,
    )
    from fire_agent_demo.shared.resources import load_resource_bundle

    bundle = load_resource_bundle(REPO_ROOT / "configs/resources/default_v1.yaml")
    parent_sha = str((bundle.manifest or {}).get("resource_bundle_sha256") or "")
    disabled = resolve_disabled_resources(
        experiment_type="resource_ablation",
        resource_ablation_id="resource_no_4b",
        disabled_resources=None,
    )
    filtered, suppress = apply_resource_ablation(bundle, disabled)
    fp = compute_effective_resource_fingerprint(
        parent_bundle=bundle,
        filtered_bundle=filtered,
        suppress_dynamic=suppress,
        experiment_type="resource_ablation",
        resource_ablation_id="resource_no_4b",
        disabled_resources=disabled,
    )
    assert fp.effective_resource_bundle_sha256 != parent_sha
    assert fp.effective_resource_bundle_sha256 != fp.parent_resource_bundle_sha256
    # Different ablation → different effective SHA.
    disabled_4a = resolve_disabled_resources(
        experiment_type="resource_ablation",
        resource_ablation_id="resource_no_4a",
        disabled_resources=None,
    )
    filtered_4a, suppress_4a = apply_resource_ablation(bundle, disabled_4a)
    fp_4a = compute_effective_resource_fingerprint(
        parent_bundle=bundle,
        filtered_bundle=filtered_4a,
        suppress_dynamic=suppress_4a,
        experiment_type="resource_ablation",
        resource_ablation_id="resource_no_4a",
        disabled_resources=disabled_4a,
    )
    assert fp_4a.effective_resource_bundle_sha256 != fp.effective_resource_bundle_sha256


def test_resume_uses_execution_id(tmp_path: Path) -> None:
    from fire_agent_demo.control_planes.evaluation.resource_experiments.checkpointing import (
        CheckpointStore,
    )
    from fire_agent_demo.control_planes.evaluation.resource_experiments.runner import (
        run_resource_experiment,
    )

    config_path = _write_tiny_experiment(
        tmp_path,
        experiment_id="resume_exec_v1",
        max_cases=2,
        warmup_cases=1,
        repetitions=1,
        resume=True,
    )
    experiment = load_experiment_config(config_path, max_cases=2, workers=1)
    first = run_resource_experiment(experiment, run_id="resume_exec")
    run_dir = Path(first["run_dir"])
    state = json.loads((run_dir / "run_state.json").read_text(encoding="utf-8"))
    assert state["completed_execution_ids"]
    assert all(
        eid.startswith("warmup::") or eid.startswith("formal::")
        for eid in state["completed_execution_ids"]
    )
    assert (run_dir / "completed_execution_ids.jsonl").is_file()

    # Simulate partial resume: drop one formal execution and re-run.
    completed = [
        eid
        for eid in state["completed_execution_ids"]
        if not eid.startswith("formal::")
    ]
    fingerprints = {
        key: state[key]
        for key in (
            "experiment_config_sha256",
            "resource_bundle_sha256",
            "runtime_config_sha256",
            "dataset_sha256",
            "method",
            "agent_brain_mode",
            "shard_count",
            "shard_index",
            "repetitions",
            "warmup_cases",
        )
    }
    store = CheckpointStore(
        run_dir=run_dir,
        fingerprints=fingerprints,
        completed_execution_ids=completed,
        failed_execution_ids=[],
        case_order=list(state.get("case_order") or []),
        execution_order=list(state.get("execution_order") or []),
        warmup_case_ids=list(state.get("warmup_case_ids") or []),
        status="running",
    )
    store.persist()
    second = run_resource_experiment(experiment, resume_run_dir=run_dir)
    assert second["formal_execution_count"] == 2
    resumed_state = json.loads((run_dir / "run_state.json").read_text(encoding="utf-8"))
    formal_done = [
        eid
        for eid in resumed_state["completed_execution_ids"]
        if eid.startswith("formal::")
    ]
    assert len(formal_done) == 2
