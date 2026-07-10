"""Main Resource Experiment Runner loop."""

from __future__ import annotations

import copy
import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import time
import yaml

from fire_agent_demo.config import config_fingerprint, load_runtime_config
from fire_agent_demo.evaluation.fireagent_bench.core.io import read_jsonl
from fire_agent_demo.evaluation.fireagent_bench.core.schema import validate_case
from fire_agent_demo.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark
from fire_agent_demo.evaluation.resource_experiments.checkpointing import (
    CheckpointStore,
    atomic_write_json,
    atomic_write_jsonl,
    atomic_write_text,
    build_resume_fingerprints,
)
from fire_agent_demo.evaluation.resource_experiments.config import (
    ExperimentConfig,
    experiment_config_sha256,
    load_experiment_config,
)
from fire_agent_demo.evaluation.resource_experiments.performance import (
    build_performance_summary,
)
from fire_agent_demo.evaluation.resource_experiments.registry import (
    build_environment_json,
    build_experiment_manifest,
    git_clean_at_start,
    write_registry_artifacts,
)
from fire_agent_demo.evaluation.resource_experiments.reporting import write_summary_md
from fire_agent_demo.evaluation.resource_experiments.scheduling import (
    run_indexed,
    select_shard,
)
from fire_agent_demo.paths import PROJECT_ROOT
from fire_agent_demo.resources import load_resource_bundle
from fire_agent_demo.resources.cache import ResourceCache
from fire_agent_demo.resources.models import LoadedResourceBundle
from fire_agent_demo.scenario_runner.inputs import online_input_only, resolve_dynamic_state
from fire_agent_demo.scenario_runner.outputs import build_failed_record, build_run_record


@dataclass
class CaseResult:
    index: int
    case_id: str
    is_warmup: bool
    status: str
    latency_ms: float
    prediction: dict[str, Any] | None
    failure: dict[str, Any] | None
    module_latency_ms: dict[str, float]
    provider_llm_calls: int
    mock_llm_calls: int
    case: dict[str, Any]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize_disabled_token(token: str) -> str:
    return str(token).strip().lower().replace("-", "_")


def apply_resource_ablation(
    bundle: LoadedResourceBundle,
    disabled_resources: list[str],
) -> tuple[LoadedResourceBundle, bool]:
    """Filter loaded records in-memory; never reload from disk.

    Returns (filtered_bundle, suppress_dynamic_snapshots).
    """
    tokens = {_normalize_disabled_token(item) for item in disabled_resources}
    rules = list(bundle.rule_records)
    chunks = list(bundle.evidence_chunks)
    triples = list(bundle.kg_triples)
    suppress_dynamic = False

    if tokens & {"rules", "4a", "rule_layer", "rule"}:
        rules = []
    if tokens & {"evidence", "chunks", "evidence_chunks", "4b_evidence"}:
        chunks = []
    if tokens & {"triples", "kg_triples", "4b_triples", "triple"}:
        triples = []
    if tokens & {"4b", "knowledge", "knowledge_layer"}:
        chunks = []
        triples = []
    if tokens & {"dynamic", "4c", "dynamic_snapshot", "dynamic_layer", "dynamic_state"}:
        suppress_dynamic = True

    filtered = LoadedResourceBundle(
        config=bundle.config,
        rule_records=rules,
        evidence_chunks=chunks,
        kg_triples=triples,
        manifest=dict(bundle.manifest),
        load_metrics=dict(bundle.load_metrics),
        repo_root=bundle.repo_root,
        rule_directory=bundle.rule_directory,
        knowledge_directory=bundle.knowledge_directory,
        evidence_file=bundle.evidence_file,
        triple_file=bundle.triple_file,
        rule_files=bundle.rule_files,
        validation_report=dict(bundle.validation_report),
    )
    return filtered, suppress_dynamic


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix().replace("\\", "/")


def _write_resolved_yamls(
    run_dir: Path,
    *,
    experiment: ExperimentConfig,
    runtime_config: Any,
) -> None:
    atomic_write_text(
        run_dir / "experiment_config.resolved.yaml",
        yaml.safe_dump(
            experiment.to_resolved_dict(),
            sort_keys=False,
            allow_unicode=True,
        ),
    )
    atomic_write_text(
        run_dir / "runtime_config.resolved.yaml",
        yaml.safe_dump(
            runtime_config.to_resolved_dict(),
            sort_keys=False,
            allow_unicode=True,
        ),
    )


def _execute_one_case(
    *,
    case: dict[str, Any],
    index: int,
    is_warmup: bool,
    experiment: ExperimentConfig,
    resource_bundle: LoadedResourceBundle,
    runtime_config: Any,
    suppress_dynamic: bool,
) -> CaseResult:
    case_id = str(case["case_id"])
    online = online_input_only(case)
    scenario = str(online.get("scenario") or "")
    if suppress_dynamic:
        dynamic_state = None
        dynamic_source = "none"
    else:
        dynamic_state, dynamic_source = resolve_dynamic_state(
            cli_state=None,
            row=online,
            resource_bundle=resource_bundle,
        )

    started = time.perf_counter()
    try:
        record = build_run_record(
            scenario=scenario,
            scenario_id=case_id,
            method=experiment.method,
            input_llm_mode=experiment.input_llm_mode,
            agent_llm_mode=experiment.agent_llm_mode,
            dynamic_state=dynamic_state,
            dynamic_source=dynamic_source,
            include_full_trace=False,
            gold_accessed=False,
            resource_bundle=resource_bundle,
            runtime_config=runtime_config,
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        # Prefer pipeline timing when present.
        run_cfg = record.get("run_config") or {}
        module_latency = dict(run_cfg.get("module_latency_ms") or {})
        if record.get("canonical_prediction"):
            runtime = (record["canonical_prediction"].get("runtime") or {})
            if runtime.get("latency_ms") is not None:
                latency_ms = float(runtime["latency_ms"])
        prediction = record.get("canonical_prediction")
        if experiment.experiment_type == "resource_ablation" and isinstance(
            prediction, dict
        ):
            run_config = dict(prediction.get("run_config") or {})
            run_config["experiment_type"] = "resource_ablation"
            run_config["resource_ablation_id"] = experiment.resource_ablation_id
            run_config["disabled_resources"] = list(experiment.disabled_resources)
            run_config["reexecution"] = True
            run_config["causal_module_claim"] = False
            prediction = {**prediction, "run_config": run_config}
        return CaseResult(
            index=index,
            case_id=case_id,
            is_warmup=is_warmup,
            status="ok",
            latency_ms=float(latency_ms),
            prediction=prediction if isinstance(prediction, dict) else None,
            failure=None,
            module_latency_ms={str(k): float(v) for k, v in module_latency.items()},
            provider_llm_calls=int(run_cfg.get("provider_llm_call_count") or 0),
            mock_llm_calls=int(run_cfg.get("mock_llm_call_count") or 0),
            case=case,
        )
    except Exception as exc:  # noqa: BLE001
        latency_ms = (time.perf_counter() - started) * 1000.0
        failed = build_failed_record(
            scenario=scenario,
            scenario_id=case_id,
            method=experiment.method,
            input_llm_mode=experiment.input_llm_mode,
            agent_llm_mode=experiment.agent_llm_mode,
            exc=exc,
        )
        return CaseResult(
            index=index,
            case_id=case_id,
            is_warmup=is_warmup,
            status="failed",
            latency_ms=float(latency_ms),
            prediction=None,
            failure={
                "case_id": case_id,
                "error_type": failed.get("error_type"),
                "error_message": failed.get("error_message"),
                "is_warmup": is_warmup,
            },
            module_latency_ms={},
            provider_llm_calls=0,
            mock_llm_calls=0,
            case=case,
        )


def _persist_progress(
    run_dir: Path,
    *,
    checkpoint: CheckpointStore,
    results: list[CaseResult],
) -> None:
    predictions = [
        row.prediction
        for row in results
        if row.status == "ok" and isinstance(row.prediction, dict)
    ]
    failures = [row.failure for row in results if row.failure is not None]
    atomic_write_jsonl(run_dir / "predictions.jsonl", predictions)
    atomic_write_jsonl(run_dir / "failures.jsonl", failures)  # type: ignore[arg-type]
    checkpoint.persist()


def run_resource_experiment(
    config: ExperimentConfig | str | Path,
    *,
    run_id: str | None = None,
    resume_run_dir: Path | None = None,
) -> dict[str, Any]:
    """Execute a resource experiment and write Part G artifacts.

    Resources and runtime config are loaded exactly once before cases.
    """
    if not isinstance(config, ExperimentConfig):
        experiment = load_experiment_config(config)
    else:
        experiment = config

    git_clean = git_clean_at_start()
    wall_started = time.perf_counter()

    # Load resource + runtime ONCE.
    resource_cache = ResourceCache()
    base_bundle = load_resource_bundle(experiment.resource_config)
    resource_cache.preload(base_bundle)
    runtime_config = load_runtime_config(experiment.runtime_config)
    bundle, suppress_dynamic = apply_resource_ablation(
        resource_cache.get(), experiment.disabled_resources
    )
    # Ablation filters in-memory only; cache must not reload.
    assert resource_cache.metrics()["resource_reload_count"] == 0

    cases = read_jsonl(experiment.cases_path)
    validated = [validate_case(case) for case in cases]
    if experiment.max_cases is not None:
        validated = validated[: max(int(experiment.max_cases), 0)]
    sharded = select_shard(
        validated,
        shard_count=experiment.shard_count,
        shard_index=experiment.shard_index,
    )
    # Expand repetitions while preserving base order blocks.
    work_cases: list[dict[str, Any]] = []
    for _rep in range(max(experiment.repetitions, 1)):
        work_cases.extend(copy.deepcopy(sharded))

    case_ids = [str(case["case_id"]) for case in work_cases]
    warmup_n = min(int(experiment.warmup_cases), len(work_cases))
    # Keep at least one formal case when evaluation is requested.
    if experiment.evaluate and len(work_cases) > 0 and warmup_n >= len(work_cases):
        warmup_n = max(0, len(work_cases) - 1)
    warmup_ids = case_ids[:warmup_n]

    dataset_sha = sha256_file(experiment.cases_path)
    resolved_payload = experiment.to_resolved_dict()
    exp_sha = experiment_config_sha256(resolved_payload)
    resource_sha = str((bundle.manifest or {}).get("resource_bundle_sha256") or "")
    runtime_sha = config_fingerprint(runtime_config)
    fingerprints = build_resume_fingerprints(
        experiment_config_sha256=exp_sha,
        resource_bundle_sha256=resource_sha,
        runtime_config_sha256=runtime_sha,
        dataset_sha256=dataset_sha,
        method=experiment.method,
        input_llm_mode=experiment.input_llm_mode,
        agent_llm_mode=experiment.agent_llm_mode,
        shard_count=experiment.shard_count,
        shard_index=experiment.shard_index,
    )

    if resume_run_dir is not None:
        run_dir = Path(resume_run_dir)
        run_id_value = run_dir.name
        checkpoint = CheckpointStore.load_for_resume(run_dir, fingerprints)
    else:
        run_id_value = run_id or str(uuid.uuid4())
        run_dir = experiment.output_root / experiment.experiment_id / run_id_value
        run_dir.mkdir(parents=True, exist_ok=True)
        if experiment.resume and (run_dir / "run_state.json").is_file():
            checkpoint = CheckpointStore.load_for_resume(run_dir, fingerprints)
        else:
            checkpoint = CheckpointStore.create(
                run_dir,
                fingerprints,
                case_order=case_ids,
                warmup_case_ids=warmup_ids,
            )

    _write_resolved_yamls(run_dir, experiment=experiment, runtime_config=runtime_config)

    done = set(checkpoint.completed_case_ids) | set(checkpoint.failed_case_ids)
    pending: list[tuple[int, dict[str, Any], bool]] = []
    for index, case in enumerate(work_cases):
        case_id = str(case["case_id"])
        if case_id in done:
            continue
        pending.append((index, case, index < warmup_n))

    results_by_index: dict[int, CaseResult] = {}

    # Reload prior predictions/failures for resume continuity.
    prior_predictions: dict[str, dict[str, Any]] = {}
    pred_path = run_dir / "predictions.jsonl"
    if pred_path.is_file():
        for row in read_jsonl(pred_path):
            if isinstance(row, dict) and row.get("case_id"):
                prior_predictions[str(row["case_id"])] = row

    def _worker(local_index: int, item: tuple[int, dict[str, Any], bool]) -> CaseResult:
        index, case, is_warmup = item
        return _execute_one_case(
            case=case,
            index=index,
            is_warmup=is_warmup,
            experiment=experiment,
            resource_bundle=bundle,
            runtime_config=runtime_config,
            suppress_dynamic=suppress_dynamic,
        )

    failure_count = len(checkpoint.failed_case_ids)
    completed_results: list[CaseResult] = []

    # Process in chunks for checkpointing while preserving global order.
    chunk_size = max(int(experiment.checkpoint_every), 1)
    for start in range(0, len(pending), chunk_size):
        chunk = pending[start : start + chunk_size]
        chunk_results = run_indexed(
            chunk,
            _worker,
            workers=experiment.workers,
            preserve_order=experiment.preserve_input_order,
        )
        for result in chunk_results:
            results_by_index[result.index] = result
            completed_results.append(result)
            if result.status == "ok":
                checkpoint.mark_completed(result.case_id)
            else:
                checkpoint.mark_failed(result.case_id)
                failure_count += 1
                if experiment.fail_fast:
                    raise RuntimeError(
                        f"fail_fast: case {result.case_id} failed: "
                        f"{(result.failure or {}).get('error_message')}"
                    )
                if failure_count > experiment.max_failures:
                    raise RuntimeError(
                        f"max_failures exceeded ({experiment.max_failures})"
                    )

        # Merge ordered snapshot for checkpoint write.
        ordered_snapshot: list[CaseResult] = []
        for index, case in enumerate(work_cases):
            case_id = str(case["case_id"])
            if index in results_by_index:
                ordered_snapshot.append(results_by_index[index])
            elif case_id in prior_predictions:
                ordered_snapshot.append(
                    CaseResult(
                        index=index,
                        case_id=case_id,
                        is_warmup=index < warmup_n,
                        status="ok",
                        latency_ms=float(
                            (prior_predictions[case_id].get("runtime") or {}).get(
                                "latency_ms"
                            )
                            or 0.0
                        ),
                        prediction=prior_predictions[case_id],
                        failure=None,
                        module_latency_ms={},
                        provider_llm_calls=0,
                        mock_llm_calls=0,
                        case=case,
                    )
                )
        _persist_progress(run_dir, checkpoint=checkpoint, results=ordered_snapshot)

    # Build final ordered results covering all cases.
    final_results: list[CaseResult] = []
    for index, case in enumerate(work_cases):
        case_id = str(case["case_id"])
        if index in results_by_index:
            final_results.append(results_by_index[index])
        elif case_id in prior_predictions:
            final_results.append(
                CaseResult(
                    index=index,
                    case_id=case_id,
                    is_warmup=index < warmup_n,
                    status="ok",
                    latency_ms=float(
                        (prior_predictions[case_id].get("runtime") or {}).get(
                            "latency_ms"
                        )
                        or 0.0
                    ),
                    prediction=prior_predictions[case_id],
                    failure=None,
                    module_latency_ms={},
                    provider_llm_calls=0,
                    mock_llm_calls=0,
                    case=case,
                )
            )
        elif case_id in checkpoint.failed_case_ids:
            final_results.append(
                CaseResult(
                    index=index,
                    case_id=case_id,
                    is_warmup=index < warmup_n,
                    status="failed",
                    latency_ms=0.0,
                    prediction=None,
                    failure={"case_id": case_id, "error_type": "resumed_failure"},
                    module_latency_ms={},
                    provider_llm_calls=0,
                    mock_llm_calls=0,
                    case=case,
                )
            )

    wall_clock = time.perf_counter() - wall_started
    reload_count = int(resource_cache.metrics()["resource_reload_count"])
    if reload_count != 0:
        raise RuntimeError(
            f"resource_reload_count must stay 0, observed {reload_count}"
        )

    formal_results = [row for row in final_results if not row.is_warmup]
    warmup_results = [row for row in final_results if row.is_warmup]
    formal_ok = [row for row in formal_results if row.status == "ok"]
    formal_failed = [row for row in formal_results if row.status != "ok"]

    performance = build_performance_summary(
        case_count=len(formal_results),
        success_count=len(formal_ok),
        failure_count=len(formal_failed),
        wall_clock_seconds=wall_clock,
        formal_latencies_ms=[row.latency_ms for row in formal_ok],
        warmup_latencies_ms=[row.latency_ms for row in warmup_results],
        module_latencies=[row.module_latency_ms for row in formal_ok],
        provider_llm_calls=sum(row.provider_llm_calls for row in final_results),
        mock_llm_calls=sum(row.mock_llm_calls for row in final_results),
        resource_reload_count=reload_count,
        warmup_wall_clock_seconds=sum(row.latency_ms for row in warmup_results) / 1000.0,
    )

    evaluation_payload: dict[str, Any] | None = None
    case_metrics_rows: list[dict[str, Any]] = []
    if experiment.evaluate and formal_ok:
        eval_cases = [row.case for row in formal_ok]
        eval_preds = [row.prediction for row in formal_ok if row.prediction is not None]
        if len(eval_cases) == len(eval_preds):
            evaluation_payload = evaluate_benchmark(eval_cases, eval_preds)
            for item in evaluation_payload.get("per_case_results") or []:
                if isinstance(item, dict):
                    case_metrics_rows.append(item)

    predictions_out = [
        row.prediction
        for row in final_results
        if row.status == "ok" and isinstance(row.prediction, dict)
    ]
    failures_out = [row.failure for row in final_results if row.failure is not None]
    atomic_write_jsonl(run_dir / "predictions.jsonl", predictions_out)
    atomic_write_jsonl(run_dir / "failures.jsonl", failures_out)  # type: ignore[arg-type]
    atomic_write_json(run_dir / "performance.json", performance)
    if evaluation_payload is not None:
        atomic_write_json(run_dir / "evaluations.json", evaluation_payload)
    else:
        atomic_write_json(
            run_dir / "evaluations.json",
            {"evaluate": False, "reason": "evaluate disabled or no formal successes"},
        )
    atomic_write_jsonl(run_dir / "case_metrics.jsonl", case_metrics_rows)

    random_seed = getattr(
        getattr(runtime_config, "execution", None), "deterministic_seed", None
    )
    environment = build_environment_json(
        workers=experiment.workers,
        random_seed=int(random_seed) if random_seed is not None else None,
        api_provider=None,
        api_model=None,
    )
    manifest = build_experiment_manifest(
        experiment_id=experiment.experiment_id,
        run_id=run_id_value,
        dataset_path=_rel(experiment.cases_path),
        dataset_sha256=dataset_sha,
        split=experiment.split,
        case_count=len(work_cases),
        resource_manifest=bundle.manifest,
        runtime_config_id=runtime_config.config_id,
        runtime_config_sha256=runtime_sha,
        method=experiment.method,
        input_llm_mode=experiment.input_llm_mode,
        agent_llm_mode=experiment.agent_llm_mode,
        provider_llm_call_count=int(performance["provider_llm_calls"]),
        mock_llm_call_count=int(performance["mock_llm_calls"]),
        experiment_type=experiment.experiment_type,
        resource_ablation_id=experiment.resource_ablation_id,
        disabled_resources=experiment.disabled_resources,
        shard_count=experiment.shard_count,
        shard_index=experiment.shard_index,
        shard_case_count=len(sharded),
        formal_eligible=False,
        git_clean=git_clean,
    )
    write_registry_artifacts(
        run_dir,
        manifest=manifest,
        environment=environment,
        resource_manifest=bundle.manifest,
    )
    write_summary_md(
        run_dir,
        manifest=manifest,
        performance=performance,
        evaluation=evaluation_payload,
    )

    checkpoint.status = "completed"
    checkpoint.case_order = case_ids
    checkpoint.warmup_case_ids = warmup_ids
    checkpoint.persist()

    return {
        "run_dir": str(run_dir),
        "run_id": run_id_value,
        "manifest": manifest,
        "performance": performance,
        "evaluation": evaluation_payload,
        "case_count": len(work_cases),
        "formal_case_count": len(formal_results),
        "resource_reload_count": reload_count,
    }
