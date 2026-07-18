"""Main Resource Experiment Runner loop."""

from __future__ import annotations

import copy
import hashlib
import statistics
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import time
import yaml

from fire_agent_demo.shared.config import config_fingerprint, load_runtime_config
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import validate_case
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark
from fire_agent_demo.control_planes.evaluation.freeze.preflight import behind_main_count
from fire_agent_demo.control_planes.evaluation.resource_experiments.checkpointing import (
    CheckpointStore,
    atomic_write_json,
    atomic_write_jsonl,
    atomic_write_text,
    build_resume_fingerprints,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.config import (
    ExperimentConfig,
    experiment_config_sha256,
    load_experiment_config,
    resolved_required_layers_dict,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.effective_contract import (
    PreExecutionContractBlockedError,
    PreExecutionContractResult,
    build_formal_eligibility_evidence,
    build_formal_ineligibility_reasons,
    compute_final_formal_eligible,
    validate_post_execution_integrity,
    validate_pre_execution_effective_contract,
)
from fire_agent_demo.control_planes.evaluation.freeze.performance_integrity_validator import (
    validate_performance_integrity,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.formal_gate import (
    FormalExperimentBlockedError,
    FormalGateResult,
    evaluate_formal_experiment_gate,
    formal_gate_to_dict,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.performance import (
    build_performance_summary,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.registry import (
    build_environment_json,
    build_experiment_manifest,
    git_clean_at_start,
    write_registry_artifacts,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.reporting import write_summary_md
from fire_agent_demo.control_planes.evaluation.resource_experiments.resume_integrity import (
    resume_integrity_to_dict,
    validate_resume_integrity,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.scheduling import (
    run_indexed,
    select_shard,
)
from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import get_chunk_id, get_triple_id
from fire_agent_demo.runtime.stages.context.evidence.knowledge.rule_matcher import get_record_id
from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.shared.resources import load_resource_bundle
from fire_agent_demo.shared.resources.cache import ResourceCache
from fire_agent_demo.shared.resources.fingerprint import sha256_text, stable_json_dumps
from fire_agent_demo.shared.resources.disabled_resources import (
    disabled_tokens_affect_evidence,
    disabled_tokens_affect_rules,
    disabled_tokens_affect_triples,
    disabled_tokens_suppress_dynamic,
    normalize_disabled_resources,
)
from fire_agent_demo.shared.resources.manifest import (
    build_effective_resource_manifest_from_bundle,
    build_resource_manifest,
)
from fire_agent_demo.shared.resources.models import LoadedResourceBundle

import importlib

_scenario_inputs = importlib.import_module(
    "fire_agent_demo.control_planes.scenario_runner.inputs"
)
_scenario_outputs = importlib.import_module(
    "fire_agent_demo.control_planes.scenario_runner.outputs"
)
online_input_only = _scenario_inputs.online_input_only
resolve_dynamic_state = _scenario_inputs.resolve_dynamic_state
build_failed_record = _scenario_outputs.build_failed_record
build_run_record = _scenario_outputs.build_run_record


@dataclass(frozen=True)
class ExperimentWorkItem:
    execution_id: str
    case_id: str
    repetition_index: int
    phase: Literal["warmup", "formal"]
    input_index: int
    case: dict[str, Any]


@dataclass
class CaseResult:
    execution_id: str
    index: int
    case_id: str
    repetition_index: int
    phase: Literal["warmup", "formal"]
    status: str
    latency_ms: float
    prediction: dict[str, Any] | None
    failure: dict[str, Any] | None
    module_latency_ms: dict[str, float]
    provider_llm_calls: int
    mock_llm_calls: int
    case: dict[str, Any]

    @property
    def is_warmup(self) -> bool:
        return self.phase == "warmup"


@dataclass(frozen=True)
class AblationFingerprint:
    parent_resource_bundle_id: str | None
    parent_resource_bundle_sha256: str | None
    effective_resource_bundle_id: str
    effective_resource_bundle_sha256: str
    effective_rule_count: int
    effective_evidence_chunk_count: int
    effective_triple_count: int
    suppress_dynamic_snapshots: bool
    resource_ablation_id: str | None
    disabled_resources: tuple[str, ...]
    is_ablation: bool


class ResourceMutationDetectedError(RuntimeError):
    """Raised when parent resource files change during an experiment run."""

    def __init__(
        self,
        *,
        start_sha: str,
        end_sha: str,
        run_dir: Path | None = None,
    ) -> None:
        self.start_sha = start_sha
        self.end_sha = end_sha
        self.run_dir = run_dir
        super().__init__(
            "resource mutation detected during experiment: "
            f"start={start_sha[:16]}… end={end_sha[:16]}…"
        )


def _resource_formal_eligible_after_ablation(
    parent_manifest: dict[str, Any],
    ablation: AblationFingerprint,
) -> tuple[bool, list[str]]:
    """Pure deletion ablation inherits parent review posture when eligible."""
    reasons: list[str] = []
    parent_eligible = bool(parent_manifest.get("formal_resource_eligible"))
    actual_status = str(parent_manifest.get("actual_review_status") or "")
    if not parent_eligible:
        reasons.append("parent_not_formal_resource_eligible")
    if actual_status != "approved_only":
        reasons.append("parent_actual_review_status_not_approved_only")
    # Ablation only removes in-memory assets; never introduces unreviewed records.
    eligible = parent_eligible and actual_status == "approved_only"
    return eligible, reasons


def build_effective_resource_manifest(
    *,
    parent_manifest: dict[str, Any],
    ablation: AblationFingerprint,
    filtered_bundle: LoadedResourceBundle | None = None,
) -> dict[str, Any]:
    """Build the effective (post-ablation) resource manifest for execution."""
    if filtered_bundle is None:
        # Legacy fallback when only counts are available.
        if not ablation.is_ablation:
            effective = dict(parent_manifest)
            effective["parent_resource_bundle_id"] = None
            effective["parent_resource_bundle_sha256"] = None
            effective["effective_resource_bundle_id"] = ablation.effective_resource_bundle_id
            effective["effective_resource_bundle_sha256"] = (
                ablation.effective_resource_bundle_sha256
            )
            effective["resource_ablation_id"] = None
            effective["disabled_resources"] = []
            effective["effective_rule_count"] = ablation.effective_rule_count
            effective["effective_evidence_chunk_count"] = (
                ablation.effective_evidence_chunk_count
            )
            effective["effective_triple_count"] = ablation.effective_triple_count
            effective["dynamic_snapshot_suppressed"] = bool(
                ablation.suppress_dynamic_snapshots
            )
            effective["resource_formal_eligible"] = bool(
                parent_manifest.get("formal_resource_eligible")
            )
            effective["formal_resource_eligible"] = effective["resource_formal_eligible"]
            effective["formal_ineligibility_reasons"] = []
            return effective
        resource_eligible, ineligibility = _resource_formal_eligible_after_ablation(
            parent_manifest, ablation
        )
        effective = dict(parent_manifest)
        rule_layer = dict(effective.get("rule_layer") or {})
        knowledge_layer = dict(effective.get("knowledge_layer") or {})
        rule_layer["record_count"] = ablation.effective_rule_count
        knowledge_layer["evidence_chunk_count"] = ablation.effective_evidence_chunk_count
        knowledge_layer["triple_count"] = ablation.effective_triple_count
        effective.update(
            {
                "bundle_id": ablation.effective_resource_bundle_id,
                "resource_bundle_sha256": ablation.effective_resource_bundle_sha256,
                "parent_resource_bundle_id": ablation.parent_resource_bundle_id,
                "parent_resource_bundle_sha256": ablation.parent_resource_bundle_sha256,
                "effective_resource_bundle_id": ablation.effective_resource_bundle_id,
                "effective_resource_bundle_sha256": ablation.effective_resource_bundle_sha256,
                "resource_ablation_id": ablation.resource_ablation_id,
                "disabled_resources": sorted(set(ablation.disabled_resources)),
                "effective_rule_count": ablation.effective_rule_count,
                "effective_evidence_chunk_count": ablation.effective_evidence_chunk_count,
                "effective_triple_count": ablation.effective_triple_count,
                "dynamic_snapshot_suppressed": bool(ablation.suppress_dynamic_snapshots),
                "rule_layer": rule_layer,
                "knowledge_layer": knowledge_layer,
                "resource_formal_eligible": resource_eligible,
                "formal_resource_eligible": resource_eligible,
                "formal_ineligibility_reasons": ineligibility,
                "real_world_execution_allowed": False,
            }
        )
        return effective
    return build_effective_resource_manifest_from_bundle(
        parent_manifest=parent_manifest,
        filtered_bundle=filtered_bundle,
        ablation=ablation,
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()



def _record_ids(
    records: list[dict[str, Any]],
    *,
    kind: Literal["rule", "evidence", "triple"],
) -> list[str]:
    ids: list[str] = []
    for index, record in enumerate(records):
        if kind == "rule":
            ids.append(get_record_id(record, "rule", index))
        elif kind == "evidence":
            ids.append(str(record.get("_chunk_id") or get_chunk_id(record)))
        else:
            ids.append(str(record.get("_triple_id") or get_triple_id(record)))
    return sorted({item for item in ids if item})


def compute_effective_resource_fingerprint(
    *,
    parent_bundle: LoadedResourceBundle,
    filtered_bundle: LoadedResourceBundle,
    suppress_dynamic: bool,
    experiment_type: str,
    resource_ablation_id: str | None,
    disabled_resources: list[str],
) -> AblationFingerprint:
    """Derive parent/effective resource identity after in-memory ablation."""
    parent_id = str(
        (parent_bundle.manifest or {}).get("bundle_id")
        or parent_bundle.config.bundle_id
        or ""
    )
    parent_sha = str(
        (parent_bundle.manifest or {}).get("resource_bundle_sha256") or ""
    )
    parent_config_sha = str(
        (parent_bundle.manifest or {}).get("bundle_config_sha256") or ""
    )
    is_ablation = (
        experiment_type == "resource_ablation"
        or bool(resource_ablation_id)
        or bool(disabled_resources)
    )
    rule_ids = _record_ids(filtered_bundle.rule_records, kind="rule")
    evidence_ids = _record_ids(filtered_bundle.evidence_chunks, kind="evidence")
    triple_ids = _record_ids(filtered_bundle.kg_triples, kind="triple")
    disabled_sorted = tuple(normalize_disabled_resources(disabled_resources))

    if not is_ablation:
        return AblationFingerprint(
            parent_resource_bundle_id=None,
            parent_resource_bundle_sha256=None,
            effective_resource_bundle_id=parent_id,
            effective_resource_bundle_sha256=parent_sha,
            effective_rule_count=len(filtered_bundle.rule_records),
            effective_evidence_chunk_count=len(filtered_bundle.evidence_chunks),
            effective_triple_count=len(filtered_bundle.kg_triples),
            suppress_dynamic_snapshots=suppress_dynamic,
            resource_ablation_id=None,
            disabled_resources=(),
            is_ablation=False,
        )

    ablation_key = resource_ablation_id or (
        "+".join(disabled_sorted) if disabled_sorted else "custom"
    )
    effective_id = f"{parent_id}::{ablation_key}"
    payload = {
        "parent_resource_bundle_sha256": parent_sha,
        "parent_bundle_config_sha256": parent_config_sha,
        "resource_ablation_id": resource_ablation_id,
        "disabled_resources": list(disabled_sorted),
        "rule_ids": rule_ids,
        "evidence_ids": evidence_ids,
        "triple_ids": triple_ids,
        "suppress_dynamic_snapshots": bool(suppress_dynamic),
    }
    effective_sha = sha256_text(stable_json_dumps(payload))
    return AblationFingerprint(
        parent_resource_bundle_id=parent_id,
        parent_resource_bundle_sha256=parent_sha,
        effective_resource_bundle_id=effective_id,
        effective_resource_bundle_sha256=effective_sha,
        effective_rule_count=len(filtered_bundle.rule_records),
        effective_evidence_chunk_count=len(filtered_bundle.evidence_chunks),
        effective_triple_count=len(filtered_bundle.kg_triples),
        suppress_dynamic_snapshots=suppress_dynamic,
        resource_ablation_id=resource_ablation_id,
        disabled_resources=disabled_sorted,
        is_ablation=True,
    )


def apply_resource_ablation(
    bundle: LoadedResourceBundle,
    disabled_resources: list[str],
) -> tuple[LoadedResourceBundle, bool]:
    """Filter loaded records in-memory; never reload from disk."""
    tokens = set(normalize_disabled_resources(disabled_resources))
    rules = list(bundle.rule_records)
    chunks = list(bundle.evidence_chunks)
    triples = list(bundle.kg_triples)
    suppress_dynamic = disabled_tokens_suppress_dynamic(tokens)

    if disabled_tokens_affect_rules(tokens):
        rules = []
    if disabled_tokens_affect_evidence(tokens):
        chunks = []
    if disabled_tokens_affect_triples(tokens):
        triples = []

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


def build_experiment_work_items(
    sharded_cases: list[dict[str, Any]],
    *,
    warmup_cases: int,
    repetitions: int,
) -> list[ExperimentWorkItem]:
    """Warmup copies first N unique cases, then full formal set × repetitions."""
    unique = list(sharded_cases)
    warmup_n = min(max(int(warmup_cases), 0), len(unique))
    reps = max(int(repetitions), 1)
    items: list[ExperimentWorkItem] = []
    input_index = 0

    for warmup_index, case in enumerate(unique[:warmup_n]):
        case_id = str(case["case_id"])
        items.append(
            ExperimentWorkItem(
                execution_id=f"warmup::{case_id}::{warmup_index}",
                case_id=case_id,
                repetition_index=0,
                phase="warmup",
                input_index=input_index,
                case=copy.deepcopy(case),
            )
        )
        input_index += 1

    for rep in range(reps):
        for case in unique:
            case_id = str(case["case_id"])
            items.append(
                ExperimentWorkItem(
                    execution_id=f"formal::{case_id}::rep_{rep}",
                    case_id=case_id,
                    repetition_index=rep,
                    phase="formal",
                    input_index=input_index,
                    case=copy.deepcopy(case),
                )
            )
            input_index += 1
    return items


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
    resource_config: Any | None = None,
) -> None:
    payload = experiment.to_resolved_dict()
    if resource_config is not None:
        payload["required_layers"] = resolved_required_layers_dict(
            experiment=experiment,
            resource_config=resource_config,
        )
    atomic_write_text(
        run_dir / "experiment_config.resolved.yaml",
        yaml.safe_dump(
            payload,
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


def _annotate_prediction(
    prediction: dict[str, Any] | None,
    *,
    work_item: ExperimentWorkItem,
    experiment: ExperimentConfig,
    ablation: AblationFingerprint,
) -> dict[str, Any] | None:
    if not isinstance(prediction, dict):
        return None
    run_config = dict(prediction.get("run_config") or {})
    run_config["execution_id"] = work_item.execution_id
    run_config["repetition_index"] = work_item.repetition_index
    run_config["phase"] = work_item.phase
    run_config["parent_resource_bundle_id"] = ablation.parent_resource_bundle_id
    run_config["parent_resource_bundle_sha256"] = ablation.parent_resource_bundle_sha256
    run_config["effective_resource_bundle_id"] = ablation.effective_resource_bundle_id
    run_config["effective_resource_bundle_sha256"] = (
        ablation.effective_resource_bundle_sha256
    )
    if ablation.is_ablation or experiment.experiment_type == "resource_ablation":
        run_config["experiment_type"] = "resource_ablation"
        run_config["resource_ablation_id"] = experiment.resource_ablation_id
        run_config["disabled_resources"] = list(experiment.disabled_resources)
        run_config["reexecution"] = True
        run_config["causal_module_claim"] = False
    annotated = {
        **prediction,
        "execution_id": work_item.execution_id,
        "repetition_index": work_item.repetition_index,
        "phase": work_item.phase,
        "run_config": run_config,
    }
    return annotated


def _execute_one_case(
    *,
    work_item: ExperimentWorkItem,
    experiment: ExperimentConfig,
    resource_bundle: LoadedResourceBundle,
    runtime_config: Any,
    suppress_dynamic: bool,
    ablation: AblationFingerprint,
) -> CaseResult:
    case = work_item.case
    case_id = work_item.case_id
    online = online_input_only(case)
    scenario = str(online.get("scenario") or "")

    started = time.perf_counter()
    try:
        if suppress_dynamic:
            dynamic_state = None
            dynamic_source = "none"
        else:
            dynamic_state, dynamic_source = resolve_dynamic_state(
                cli_state=None,
                row=online,
                resource_bundle=resource_bundle,
                case_id=case_id,
                formal_mode=bool(experiment.formal_mode),
            )
        record = build_run_record(
            scenario=scenario,
            scenario_id=case_id,
            method=experiment.method,
            agent_brain_mode=experiment.agent_brain_mode,
            dynamic_state=dynamic_state,
            dynamic_source=dynamic_source,
            include_full_trace=False,
            gold_accessed=False,
            resource_bundle=resource_bundle,
            runtime_config=runtime_config,
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        run_cfg = record.get("run_config") or {}
        module_latency = dict(run_cfg.get("module_latency_ms") or {})
        if record.get("canonical_prediction"):
            runtime = (record["canonical_prediction"].get("runtime") or {})
            if runtime.get("latency_ms") is not None:
                latency_ms = float(runtime["latency_ms"])
        prediction = _annotate_prediction(
            record.get("canonical_prediction")
            if isinstance(record.get("canonical_prediction"), dict)
            else None,
            work_item=work_item,
            experiment=experiment,
            ablation=ablation,
        )
        return CaseResult(
            execution_id=work_item.execution_id,
            index=work_item.input_index,
            case_id=case_id,
            repetition_index=work_item.repetition_index,
            phase=work_item.phase,
            status="ok",
            latency_ms=float(latency_ms),
            prediction=prediction,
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
            agent_brain_mode=experiment.agent_brain_mode,
            exc=exc,
        )
        return CaseResult(
            execution_id=work_item.execution_id,
            index=work_item.input_index,
            case_id=case_id,
            repetition_index=work_item.repetition_index,
            phase=work_item.phase,
            status="failed",
            latency_ms=float(latency_ms),
            prediction=None,
            failure={
                "execution_id": work_item.execution_id,
                "case_id": case_id,
                "repetition_index": work_item.repetition_index,
                "phase": work_item.phase,
                "is_warmup": work_item.phase == "warmup",
                "error_type": failed.get("error_type"),
                "error_message": failed.get("error_message"),
            },
            module_latency_ms={},
            provider_llm_calls=0,
            mock_llm_calls=0,
            case=case,
        )


def _formal_predictions(results: list[CaseResult]) -> list[dict[str, Any]]:
    return [
        row.prediction
        for row in results
        if row.phase == "formal"
        and row.status == "ok"
        and isinstance(row.prediction, dict)
    ]


def _persist_progress(
    run_dir: Path,
    *,
    checkpoint: CheckpointStore,
    results: list[CaseResult],
    repetitions: int,
) -> None:
    formal_preds = _formal_predictions(results)
    failures = [row.failure for row in results if row.failure is not None]
    if repetitions <= 1:
        atomic_write_jsonl(run_dir / "predictions.jsonl", formal_preds)
    else:
        atomic_write_jsonl(run_dir / "predictions_by_execution.jsonl", formal_preds)
    atomic_write_jsonl(run_dir / "failures.jsonl", failures)  # type: ignore[arg-type]
    checkpoint.persist()


def _load_prior_predictions(
    run_dir: Path,
    *,
    repetitions: int,
) -> dict[str, dict[str, Any]]:
    prior: dict[str, dict[str, Any]] = {}
    paths = (
        [run_dir / "predictions_by_execution.jsonl", run_dir / "predictions.jsonl"]
        if repetitions > 1
        else [run_dir / "predictions.jsonl", run_dir / "predictions_by_execution.jsonl"]
    )
    for path in paths:
        if not path.is_file():
            continue
        for row in read_jsonl(path):
            if not isinstance(row, dict):
                continue
            execution_id = row.get("execution_id")
            if execution_id:
                prior[str(execution_id)] = row
            elif row.get("case_id") and repetitions <= 1:
                prior[f"formal::{row['case_id']}::rep_0"] = row
        if prior:
            break
    return prior


def _load_prior_prediction_rows(
    run_dir: Path,
    *,
    repetitions: int,
) -> list[dict[str, Any]]:
    paths = (
        [run_dir / "predictions_by_execution.jsonl", run_dir / "predictions.jsonl"]
        if repetitions > 1
        else [run_dir / "predictions.jsonl", run_dir / "predictions_by_execution.jsonl"]
    )
    rows: list[dict[str, Any]] = []
    for path in paths:
        if not path.is_file():
            continue
        for row in read_jsonl(path):
            if not isinstance(row, dict):
                continue
            if repetitions <= 1 and not row.get("execution_id") and row.get("case_id"):
                row = {**row, "execution_id": f"formal::{row['case_id']}::rep_0"}
            rows.append(row)
        if rows:
            break
    return rows


def _result_from_prior(
    work_item: ExperimentWorkItem,
    prior: dict[str, dict[str, Any]],
) -> CaseResult | None:
    prediction = prior.get(work_item.execution_id)
    if prediction is None:
        return None
    return CaseResult(
        execution_id=work_item.execution_id,
        index=work_item.input_index,
        case_id=work_item.case_id,
        repetition_index=work_item.repetition_index,
        phase=work_item.phase,
        status="ok",
        latency_ms=float((prediction.get("runtime") or {}).get("latency_ms") or 0.0),
        prediction=prediction,
        failure=None,
        module_latency_ms={},
        provider_llm_calls=0,
        mock_llm_calls=0,
        case=work_item.case,
    )


def _aggregate_evaluations_by_case(
    by_repetition: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    scores_by_case: dict[str, list[float]] = {}
    label_scores_by_case: dict[str, list[float]] = {}
    for payload in by_repetition.values():
        for row in payload.get("per_case_results") or []:
            if not isinstance(row, dict) or not row.get("case_id"):
                continue
            case_id = str(row["case_id"])
            scores_by_case.setdefault(case_id, []).append(
                float(row.get("case_safety_gated_score") or 0.0)
            )
            label_scores_by_case.setdefault(case_id, []).append(
                float(row.get("case_label_aware_safety_gated_score") or 0.0)
            )

    per_case: list[dict[str, Any]] = []
    for case_id in sorted(scores_by_case):
        scores = scores_by_case[case_id]
        label_scores = label_scores_by_case.get(case_id) or []
        per_case.append(
            {
                "case_id": case_id,
                "repetition_count": len(scores),
                "case_safety_gated_score_mean": statistics.fmean(scores),
                "case_safety_gated_score_variance": (
                    statistics.pvariance(scores) if len(scores) > 1 else 0.0
                ),
                "case_label_aware_safety_gated_score_mean": (
                    statistics.fmean(label_scores) if label_scores else 0.0
                ),
                "case_label_aware_safety_gated_score_variance": (
                    statistics.pvariance(label_scores) if len(label_scores) > 1 else 0.0
                ),
            }
        )

    overall_means = [row["case_safety_gated_score_mean"] for row in per_case]
    return {
        "aggregation": "mean_variance_by_case_id",
        "per_repetition_keys": sorted(by_repetition.keys()),
        "per_case_results": per_case,
        "summary": {
            "case_count": len(per_case),
            "mean_case_safety_gated_score": (
                statistics.fmean(overall_means) if overall_means else 0.0
            ),
        },
    }


def _evaluate_formal_results(
    formal_ok: list[CaseResult],
    *,
    repetitions: int,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None, list[dict[str, Any]]]:
    """Return (evaluations, by_repetition, aggregated, case_metrics_rows)."""
    if not formal_ok:
        return None, None, None, []

    if repetitions <= 1:
        eval_cases = [row.case for row in formal_ok]
        eval_preds = [row.prediction for row in formal_ok if row.prediction is not None]
        if len(eval_cases) != len(eval_preds):
            return None, None, None, []
        evaluation = evaluate_benchmark(eval_cases, eval_preds)
        case_metrics = [
            item
            for item in (evaluation.get("per_case_results") or [])
            if isinstance(item, dict)
        ]
        return evaluation, None, None, case_metrics

    by_repetition: dict[str, dict[str, Any]] = {}
    case_metrics: list[dict[str, Any]] = []
    for rep in range(repetitions):
        rep_rows = [row for row in formal_ok if row.repetition_index == rep]
        if not rep_rows:
            continue
        eval_cases = [row.case for row in rep_rows]
        eval_preds = [row.prediction for row in rep_rows if row.prediction is not None]
        if len(eval_cases) != len(eval_preds):
            continue
        # Gold matching uses case_id; each repetition is scored independently.
        payload = evaluate_benchmark(eval_cases, eval_preds)
        by_repetition[str(rep)] = payload
        for item in payload.get("per_case_results") or []:
            if isinstance(item, dict):
                case_metrics.append({**item, "repetition_index": rep})

    if not by_repetition:
        return None, None, None, []
    aggregated = _aggregate_evaluations_by_case(by_repetition)
    # Primary evaluations.json mirrors aggregated summary for multi-rep runs.
    return aggregated, by_repetition, aggregated, case_metrics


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
    behind_main = behind_main_count()
    wall_started = time.perf_counter()
    repetitions = max(int(experiment.repetitions), 1)

    # Load resource + runtime ONCE.
    resource_cache = ResourceCache()
    try:
        base_bundle = load_resource_bundle(experiment.resource_config)
    except Exception as exc:  # noqa: BLE001
        if bool(experiment.formal_mode):
            # Formal mode must fail closed before cases; still emit formal_gate.json.
            if resume_run_dir is not None:
                run_dir = Path(resume_run_dir)
                run_id_value = run_dir.name
            else:
                run_id_value = run_id or str(uuid.uuid4())
                run_dir = (
                    experiment.output_root / experiment.experiment_id / run_id_value
                )
            run_dir.mkdir(parents=True, exist_ok=True)
            blocked = FormalGateResult(
                formal_mode=True,
                passed=False,
                formal_eligible=False,
                reasons=[
                    "resource_bundle_load_failed",
                    "resource_not_formal_eligible",
                ],
                git_clean=git_clean,
                behind_main=behind_main,
                resource_formal_eligible=False,
                mock_mode_used=experiment.agent_brain_mode == "llm_mock",
                default_mock_dynamic_allowed=False,
                runtime_asset_mutation_allowed=False,
                execution_class="formal",
            )
            atomic_write_json(
                run_dir / "formal_gate.json",
                {
                    **formal_gate_to_dict(blocked),
                    "load_error": str(exc),
                    "experiment_status": "blocked",
                },
            )
            raise FormalExperimentBlockedError(blocked) from exc
        raise
    resource_cache.preload(base_bundle)
    runtime_started = time.perf_counter()
    runtime_config = load_runtime_config(experiment.runtime_config)
    runtime_config_load_latency_ms = round(
        (time.perf_counter() - runtime_started) * 1000.0,
        3,
    )
    bundle, suppress_dynamic = apply_resource_ablation(
        resource_cache.get(), experiment.disabled_resources
    )
    ablation = compute_effective_resource_fingerprint(
        parent_bundle=base_bundle,
        filtered_bundle=bundle,
        suppress_dynamic=suppress_dynamic,
        experiment_type=experiment.experiment_type,
        resource_ablation_id=experiment.resource_ablation_id,
        disabled_resources=list(experiment.disabled_resources),
    )
    # Ablation filters in-memory only; cache must not reload.
    assert resource_cache.metrics()["resource_reload_count"] == 0
    formal_gate_started = time.perf_counter()
    formal_gate = evaluate_formal_experiment_gate(
        experiment=experiment,
        resource_bundle=base_bundle,
        git_clean=git_clean,
        behind_main=behind_main,
    )
    formal_gate_latency_ms = round(
        (time.perf_counter() - formal_gate_started) * 1000.0,
        3,
    )

    # Resolve run directory early so blocked formal runs can still write formal_gate.json.
    if resume_run_dir is not None:
        run_dir = Path(resume_run_dir)
        run_id_value = run_dir.name
    else:
        run_id_value = run_id or str(uuid.uuid4())
        run_dir = experiment.output_root / experiment.experiment_id / run_id_value
    run_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(run_dir / "formal_gate.json", formal_gate_to_dict(formal_gate))
    if formal_gate.formal_mode and not formal_gate.passed:
        raise FormalExperimentBlockedError(formal_gate)

    # P1-8: disk fingerprint of parent bundle files at start.
    resource_bundle_sha256_start = str(
        build_resource_manifest(base_bundle).get("resource_bundle_sha256") or ""
    )

    dataset_started = time.perf_counter()
    cases = read_jsonl(experiment.cases_path)
    validated = [validate_case(case) for case in cases]
    if experiment.max_cases is not None:
        validated = validated[: max(int(experiment.max_cases), 0)]
    sharded = select_shard(
        validated,
        shard_count=experiment.shard_count,
        shard_index=experiment.shard_index,
    )
    work_items = build_experiment_work_items(
        sharded,
        warmup_cases=experiment.warmup_cases,
        repetitions=repetitions,
    )
    unique_case_ids = [str(case["case_id"]) for case in sharded]
    warmup_ids = [
        item.case_id for item in work_items if item.phase == "warmup"
    ]
    execution_order = [item.execution_id for item in work_items]
    formal_items = [item for item in work_items if item.phase == "formal"]
    dataset_load_latency_ms = round(
        (time.perf_counter() - dataset_started) * 1000.0,
        3,
    )

    dataset_sha = sha256_file(experiment.cases_path)
    resolved_payload = experiment.to_resolved_dict()
    exp_sha = experiment_config_sha256(resolved_payload)
    runtime_sha = config_fingerprint(runtime_config)
    fingerprints = build_resume_fingerprints(
        experiment_config_sha256=exp_sha,
        resource_bundle_sha256=ablation.effective_resource_bundle_sha256,
        runtime_config_sha256=runtime_sha,
        dataset_sha256=dataset_sha,
        method=experiment.method,
        agent_brain_mode=experiment.agent_brain_mode,
        shard_count=experiment.shard_count,
        shard_index=experiment.shard_index,
        repetitions=repetitions,
        warmup_cases=int(experiment.warmup_cases),
    )

    if resume_run_dir is not None and (run_dir / "run_state.json").is_file():
        checkpoint = CheckpointStore.load_for_resume(run_dir, fingerprints)
    elif experiment.resume and (run_dir / "run_state.json").is_file():
        checkpoint = CheckpointStore.load_for_resume(run_dir, fingerprints)
    else:
        checkpoint = CheckpointStore.create(
            run_dir,
            fingerprints,
            case_order=unique_case_ids,
            execution_order=execution_order,
            warmup_case_ids=warmup_ids,
        )

    parent_manifest = dict(base_bundle.manifest or {})
    effective_manifest = build_effective_resource_manifest(
        parent_manifest=parent_manifest,
        ablation=ablation,
        filtered_bundle=bundle,
    )
    from fire_agent_demo.control_planes.evaluation.freeze.resource_manifest_validator import (
        validate_resource_manifest,
    )

    effective_manifest_validation = validate_resource_manifest(effective_manifest)
    effective_manifest_validation_passed = bool(
        effective_manifest_validation.get("resource_manifest_validation_passed")
    )
    effective_manifest_sha256_start = str(
        effective_manifest.get("resource_bundle_sha256") or ""
    )

    pre_contract = validate_pre_execution_effective_contract(
        experiment=experiment,
        resource_config=base_bundle.config,
        resource_bundle=bundle,
        effective_manifest=effective_manifest,
        formal_cases=list(sharded),
        formal_gate_passed=bool(formal_gate.passed),
        formal_mode=bool(experiment.formal_mode),
        git_clean=git_clean,
        behind_main=behind_main,
        suppress_dynamic=suppress_dynamic,
        effective_manifest_validation_passed=effective_manifest_validation_passed,
    )
    pre_contract_payload = {
        "passed": pre_contract.passed,
        "reasons": list(pre_contract.reasons),
        "required_layers": list(pre_contract.required_layers),
        "available_layers": list(pre_contract.available_layers),
        "resource_formal_eligible": pre_contract.resource_formal_eligible,
    }
    if pre_contract.dynamic_state_coverage is not None:
        pre_contract_payload["dynamic_state_coverage"] = (
            pre_contract.dynamic_state_coverage.to_dict()
        )
    atomic_write_json(run_dir / "pre_execution_contract.json", pre_contract_payload)

    _write_resolved_yamls(
        run_dir,
        experiment=experiment,
        runtime_config=runtime_config,
        resource_config=base_bundle.config,
    )

    if experiment.formal_mode and not pre_contract.passed:
        raise PreExecutionContractBlockedError(pre_contract)

    done = set(checkpoint.completed_execution_ids) | set(checkpoint.failed_execution_ids)
    pending = [item for item in work_items if item.execution_id not in done]

    results_by_execution: dict[str, CaseResult] = {}
    prior_predictions = _load_prior_predictions(run_dir, repetitions=repetitions)
    prior_prediction_rows = _load_prior_prediction_rows(run_dir, repetitions=repetitions)
    integrity = validate_resume_integrity(
        completed_execution_ids=checkpoint.completed_execution_ids,
        failed_execution_ids=checkpoint.failed_execution_ids,
        execution_order=execution_order,
        predictions_by_execution_id=prior_prediction_rows,
        warmup_execution_ids=[
            item.execution_id for item in work_items if item.phase == "warmup"
        ],
    )
    atomic_write_json(run_dir / "resume_integrity.json", resume_integrity_to_dict(integrity))

    def _worker(_local_index: int, item: ExperimentWorkItem) -> CaseResult:
        return _execute_one_case(
            work_item=item,
            experiment=experiment,
            resource_bundle=bundle,
            runtime_config=runtime_config,
            suppress_dynamic=suppress_dynamic,
            ablation=ablation,
        )

    failure_count = len(checkpoint.failed_execution_ids)
    warmup_pending = [item for item in pending if item.phase == "warmup"]
    formal_pending = [item for item in pending if item.phase == "formal"]
    warmup_wall_clock_seconds = 0.0
    formal_wall_clock_seconds = 0.0

    def _run_pending_phase(phase_items: list[ExperimentWorkItem]) -> float:
        nonlocal failure_count
        if not phase_items:
            return 0.0
        phase_started = time.perf_counter()
        chunk_size = max(int(experiment.checkpoint_every), 1)
        for start in range(0, len(phase_items), chunk_size):
            chunk = phase_items[start : start + chunk_size]
            chunk_results = run_indexed(
                chunk,
                _worker,
                workers=experiment.workers,
                preserve_order=experiment.preserve_input_order,
            )
            for result in chunk_results:
                results_by_execution[result.execution_id] = result
                if result.status == "ok":
                    checkpoint.mark_completed(result.execution_id)
                else:
                    checkpoint.mark_failed(result.execution_id)
                    failure_count += 1
                    if experiment.fail_fast:
                        raise RuntimeError(
                            f"fail_fast: execution {result.execution_id} failed: "
                            f"{(result.failure or {}).get('error_message')}"
                        )
                    if failure_count > experiment.max_failures:
                        raise RuntimeError(
                            f"max_failures exceeded ({experiment.max_failures})"
                        )

            ordered_snapshot: list[CaseResult] = []
            for item in work_items:
                if item.execution_id in results_by_execution:
                    ordered_snapshot.append(results_by_execution[item.execution_id])
                else:
                    prior = _result_from_prior(item, prior_predictions)
                    if prior is not None:
                        ordered_snapshot.append(prior)
            _persist_progress(
                run_dir,
                checkpoint=checkpoint,
                results=ordered_snapshot,
                repetitions=repetitions,
            )
        return time.perf_counter() - phase_started

    warmup_wall_clock_seconds = _run_pending_phase(warmup_pending)
    formal_wall_clock_seconds = _run_pending_phase(formal_pending)

    final_results: list[CaseResult] = []
    for item in work_items:
        if item.execution_id in results_by_execution:
            final_results.append(results_by_execution[item.execution_id])
            continue
        prior = _result_from_prior(item, prior_predictions)
        if prior is not None:
            final_results.append(prior)
            continue
        if item.execution_id in checkpoint.failed_execution_ids:
            final_results.append(
                CaseResult(
                    execution_id=item.execution_id,
                    index=item.input_index,
                    case_id=item.case_id,
                    repetition_index=item.repetition_index,
                    phase=item.phase,
                    status="failed",
                    latency_ms=0.0,
                    prediction=None,
                    failure={
                        "execution_id": item.execution_id,
                        "case_id": item.case_id,
                        "phase": item.phase,
                        "is_warmup": item.phase == "warmup",
                        "error_type": "resumed_failure",
                    },
                    module_latency_ms={},
                    provider_llm_calls=0,
                    mock_llm_calls=0,
                    case=item.case,
                )
            )
            continue
        if item.execution_id in checkpoint.completed_execution_ids:
            # Warmup may complete without a persisted prediction; formal must not.
            if item.phase == "formal":
                raise RuntimeError(
                    "resume integrity violation: completed formal execution "
                    f"missing prediction: {item.execution_id}"
                )
            final_results.append(
                CaseResult(
                    execution_id=item.execution_id,
                    index=item.input_index,
                    case_id=item.case_id,
                    repetition_index=item.repetition_index,
                    phase=item.phase,
                    status="ok",
                    latency_ms=0.0,
                    prediction=None,
                    failure=None,
                    module_latency_ms={},
                    provider_llm_calls=0,
                    mock_llm_calls=0,
                    case=item.case,
                )
            )

    wall_clock = time.perf_counter() - wall_started
    reload_count = int(resource_cache.metrics()["resource_reload_count"])
    if reload_count != 0:
        raise RuntimeError(
            f"resource_reload_count must stay 0, observed {reload_count}"
        )

    # P1-8: recompute parent disk SHA before writing formal evaluations.
    resource_bundle_sha256_end = str(
        build_resource_manifest(base_bundle).get("resource_bundle_sha256") or ""
    )
    resource_mutation_detected = (
        resource_bundle_sha256_start != resource_bundle_sha256_end
    )

    formal_results = [row for row in final_results if row.phase == "formal"]
    warmup_results = [row for row in final_results if row.phase == "warmup"]
    formal_ok = [row for row in formal_results if row.status == "ok"]
    formal_failed = [row for row in formal_results if row.status != "ok"]
    warmup_failed = [row for row in warmup_results if row.status != "ok"]

    artifact_write_started = time.perf_counter()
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
        warmup_wall_clock_seconds=warmup_wall_clock_seconds,
        formal_wall_clock_seconds=formal_wall_clock_seconds,
        total_wall_clock_seconds=wall_clock,
        formal_execution_count=len(formal_results),
        unique_case_count=len(sharded),
        repetitions=repetitions,
        resource_load_latency_ms=base_bundle.load_metrics.get(
            "resource_load_latency_ms"
        ),
        runtime_config_load_latency_ms=runtime_config_load_latency_ms,
        dataset_load_latency_ms=dataset_load_latency_ms,
        formal_gate_latency_ms=formal_gate_latency_ms,
    )

    warmup_metrics = {
        "warmup_execution_count": len(warmup_results),
        "warmup_success_count": sum(1 for row in warmup_results if row.status == "ok"),
        "warmup_failure_count": len(warmup_failed),
        "warmup_case_ids": warmup_ids,
        "warmup_execution_ids": [row.execution_id for row in warmup_results],
        "latencies_ms": [row.latency_ms for row in warmup_results],
        "warmup_wall_clock_seconds": round(warmup_wall_clock_seconds, 6),
        "failures": [row.failure for row in warmup_failed if row.failure is not None],
        "discarded_from_formal_scoring": True,
    }
    atomic_write_json(run_dir / "warmup_metrics.json", warmup_metrics)

    evaluation_payload: dict[str, Any] | None = None
    evaluations_by_repetition: dict[str, Any] | None = None
    evaluations_aggregated: dict[str, Any] | None = None
    case_metrics_rows: list[dict[str, Any]] = []
    if resource_mutation_detected:
        evaluation_payload = {
            "evaluate": False,
            "experiment_status": "failed",
            "reason": "resource_mutation_detected",
            "resource_bundle_sha256_start": resource_bundle_sha256_start,
            "resource_bundle_sha256_end": resource_bundle_sha256_end,
        }
        checkpoint.status = "failed"
        atomic_write_json(
            run_dir / "resource_mutation_report.json",
            {
                "resource_mutation_detected": True,
                "resource_bundle_sha256_start": resource_bundle_sha256_start,
                "resource_bundle_sha256_end": resource_bundle_sha256_end,
                "resume_allowed": False,
                "formal_eligible": False,
            },
        )
    elif experiment.evaluate and formal_ok:
        (
            evaluation_payload,
            evaluations_by_repetition,
            evaluations_aggregated,
            case_metrics_rows,
        ) = _evaluate_formal_results(formal_ok, repetitions=repetitions)
    elif not experiment.evaluate:
        evaluation_payload = {"evaluate": False, "reason": "evaluate disabled"}
    else:
        evaluation_payload = {
            "evaluate": False,
            "reason": "evaluate disabled or no formal successes",
        }

    formal_preds = _formal_predictions(final_results)
    failures_out = [row.failure for row in final_results if row.failure is not None]
    if repetitions <= 1:
        atomic_write_jsonl(run_dir / "predictions.jsonl", formal_preds)
    else:
        atomic_write_jsonl(run_dir / "predictions_by_execution.jsonl", formal_preds)
    atomic_write_jsonl(run_dir / "failures.jsonl", failures_out)  # type: ignore[arg-type]
    if not resource_mutation_detected:
        atomic_write_json(run_dir / "performance.json", performance)
    if evaluation_payload is not None:
        atomic_write_json(run_dir / "evaluations.json", evaluation_payload)
    if evaluations_by_repetition is not None and not resource_mutation_detected:
        atomic_write_json(
            run_dir / "evaluations_by_repetition.json", evaluations_by_repetition
        )
    if evaluations_aggregated is not None and not resource_mutation_detected:
        atomic_write_json(
            run_dir / "evaluations_aggregated.json", evaluations_aggregated
        )
    if not resource_mutation_detected:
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
    parent_manifest = dict(base_bundle.manifest or {})
    effective_manifest_end = build_effective_resource_manifest(
        parent_manifest=parent_manifest,
        ablation=ablation,
        filtered_bundle=bundle,
    )
    effective_manifest_identity_unchanged = str(
        effective_manifest_end.get("resource_bundle_sha256") or ""
    ) == effective_manifest_sha256_start
    effective_manifest = effective_manifest_end

    effective_manifest_validation = validate_resource_manifest(effective_manifest)
    effective_manifest_validation_passed = bool(
        effective_manifest_validation.get("resource_manifest_validation_passed")
    )

    performance_validation = validate_performance_integrity(
        performance,
        case_metrics=case_metrics_rows,
    )
    performance_integrity_passed = (
        performance_validation.get("performance_integrity_passed") is True
    )
    atomic_write_json(
        run_dir / "performance_integrity_validation.json",
        {
            "performance_integrity_passed": performance_validation.get(
                "performance_integrity_passed"
            ),
            "status": performance_validation.get("status"),
            "errors": list(performance_validation.get("errors") or []),
            "warnings": list(performance_validation.get("warnings") or []),
            "checked_formal_execution_count": int(
                performance.get("formal_execution_count") or len(formal_results)
            ),
            "checked_case_metric_count": len(case_metrics_rows),
        },
    )

    post_integrity = validate_post_execution_integrity(
        formal_case_failures=len(formal_failed),
        resource_mutation_detected=resource_mutation_detected,
        performance_integrity_passed=performance_integrity_passed,
        resume_integrity_passed=bool(integrity.passed),
        effective_manifest_identity_unchanged=effective_manifest_identity_unchanged,
    )
    atomic_write_json(
        run_dir / "post_execution_integrity.json",
        {"passed": post_integrity.passed, "reasons": list(post_integrity.reasons)},
    )

    effective_experiment_contract_passed = bool(
        pre_contract.passed and post_integrity.passed
    )
    formal_eligibility_evidence = build_formal_eligibility_evidence(
        formal_mode=bool(experiment.formal_mode),
        parent_formal_gate_passed=bool(formal_gate.passed),
        pre_execution_effective_contract_passed=bool(pre_contract.passed),
        post_execution_integrity_passed=bool(post_integrity.passed),
        effective_experiment_contract_passed=effective_experiment_contract_passed,
        effective_manifest_validation_passed=effective_manifest_validation_passed,
        performance_integrity_passed=performance_integrity_passed,
        resource_mutation_detected=resource_mutation_detected,
        formal_case_failure_count=len(formal_failed),
        git_clean_at_start=git_clean,
        behind_main=behind_main,
    )

    final_formal_eligible = compute_final_formal_eligible(
        formal_mode=bool(experiment.formal_mode),
        formal_gate_passed=bool(formal_gate.passed),
        pre_contract_passed=bool(pre_contract.passed),
        post_integrity_passed=bool(post_integrity.passed),
        effective_manifest_validation_passed=effective_manifest_validation_passed,
        performance_integrity_passed=performance_integrity_passed,
        effective_experiment_contract_passed=effective_experiment_contract_passed,
        resource_mutation_detected=resource_mutation_detected,
        formal_case_failure_count=len(formal_failed),
    )

    if resource_mutation_detected:
        experiment_status = "failed_resource_mutation"
    elif not performance_integrity_passed:
        experiment_status = "failed_performance_integrity"
    elif formal_failed:
        experiment_status = "completed_with_failures"
    elif not experiment.formal_mode:
        experiment_status = "completed_engineering_only"
    else:
        experiment_status = "completed"

    post_run_formal_eligible = final_formal_eligible
    experiment_formal_eligible = final_formal_eligible
    contract_reasons = build_formal_ineligibility_reasons(
        formal_mode=bool(experiment.formal_mode),
        formal_gate_passed=bool(formal_gate.passed),
        pre_contract_passed=bool(pre_contract.passed),
        pre_contract_reasons=list(pre_contract.reasons),
        post_integrity_passed=bool(post_integrity.passed),
        post_integrity_reasons=list(post_integrity.reasons),
        performance_integrity_passed=performance_integrity_passed,
        effective_manifest_validation_passed=effective_manifest_validation_passed,
        effective_experiment_contract_passed=effective_experiment_contract_passed,
        resource_mutation_detected=resource_mutation_detected,
        formal_case_failure_count=len(formal_failed),
        git_clean=git_clean,
        behind_main=behind_main,
    )

    artifact_write_latency_ms = round(
        (time.perf_counter() - artifact_write_started) * 1000.0,
        3,
    )
    performance["artifact_write_latency_ms"] = artifact_write_latency_ms
    if not resource_mutation_detected:
        atomic_write_json(run_dir / "performance.json", performance)

    manifest = build_experiment_manifest(
        experiment_id=experiment.experiment_id,
        run_id=run_id_value,
        dataset_path=_rel(experiment.cases_path),
        dataset_sha256=dataset_sha,
        split=experiment.split,
        case_count=len(formal_items),
        resource_manifest=effective_manifest,
        runtime_config_id=runtime_config.config_id,
        runtime_config_sha256=runtime_sha,
        method=experiment.method,
        agent_brain_mode=experiment.agent_brain_mode,
        provider_llm_call_count=int(performance["provider_llm_calls"]),
        mock_llm_call_count=int(performance["mock_llm_calls"]),
        experiment_type=experiment.experiment_type,
        resource_ablation_id=experiment.resource_ablation_id,
        disabled_resources=experiment.disabled_resources,
        shard_count=experiment.shard_count,
        shard_index=experiment.shard_index,
        shard_case_count=len(sharded),
        formal_eligible=post_run_formal_eligible,
        formal_eligible_set_by="formal_gate_effective_contract_and_post_run_integrity",
        resource_formal_eligible=pre_contract.resource_formal_eligible,
        experiment_formal_eligible=experiment_formal_eligible,
        effective_experiment_contract_passed=effective_experiment_contract_passed,
        pre_execution_effective_contract_passed=pre_contract.passed,
        post_execution_integrity_passed=post_integrity.passed,
        formal_eligibility_evidence=formal_eligibility_evidence,
        formal_ineligibility_reasons=contract_reasons,
        performance_integrity_passed=performance_integrity_passed,
        git_clean=git_clean,
        parent_resource_bundle_id=ablation.parent_resource_bundle_id,
        parent_resource_bundle_sha256=ablation.parent_resource_bundle_sha256,
        effective_resource_bundle_id=ablation.effective_resource_bundle_id,
        effective_resource_bundle_sha256=ablation.effective_resource_bundle_sha256,
        effective_rule_count=ablation.effective_rule_count,
        effective_evidence_chunk_count=ablation.effective_evidence_chunk_count,
        effective_triple_count=ablation.effective_triple_count,
        resource_bundle_sha256_start=resource_bundle_sha256_start,
        resource_bundle_sha256_end=resource_bundle_sha256_end,
        resource_mutation_detected=resource_mutation_detected,
        warmup_cases=int(experiment.warmup_cases),
        repetitions=repetitions,
        formal_execution_count=len(formal_items),
        unique_case_count=len(sharded),
        experiment_status=experiment_status,
        execution_class=formal_gate.execution_class,
        formal_mode=bool(experiment.formal_mode),
    )
    write_registry_artifacts(
        run_dir,
        manifest=manifest,
        environment=environment,
        resource_manifest=effective_manifest,
        parent_resource_manifest=parent_manifest if ablation.is_ablation else None,
        effective_resource_manifest=effective_manifest,
    )
    write_summary_md(
        run_dir,
        manifest=manifest,
        performance=performance,
        evaluation=evaluation_payload,
    )

    if resource_mutation_detected:
        checkpoint.status = "failed"
        checkpoint.case_order = unique_case_ids
        checkpoint.execution_order = execution_order
        checkpoint.warmup_case_ids = warmup_ids
        checkpoint.persist()
        raise ResourceMutationDetectedError(
            start_sha=resource_bundle_sha256_start,
            end_sha=resource_bundle_sha256_end,
            run_dir=run_dir,
        )

    checkpoint.status = "completed"
    checkpoint.case_order = unique_case_ids
    checkpoint.execution_order = execution_order
    checkpoint.warmup_case_ids = warmup_ids
    checkpoint.persist()

    return {
        "run_dir": str(run_dir),
        "run_id": run_id_value,
        "manifest": manifest,
        "performance": performance,
        "evaluation": evaluation_payload,
        "case_count": len(formal_items),
        "formal_case_count": len(formal_results),
        "formal_execution_count": len(formal_results),
        "unique_case_count": len(sharded),
        "warmup_execution_count": len(warmup_results),
        "resource_reload_count": reload_count,
        "resource_mutation_detected": False,
        "experiment_status": experiment_status,
        "execution_class": formal_gate.execution_class,
        "formal_mode": bool(experiment.formal_mode),
        "formal_eligible": post_run_formal_eligible,
        "ablation": {
            "parent_resource_bundle_id": ablation.parent_resource_bundle_id,
            "parent_resource_bundle_sha256": ablation.parent_resource_bundle_sha256,
            "effective_resource_bundle_id": ablation.effective_resource_bundle_id,
            "effective_resource_bundle_sha256": ablation.effective_resource_bundle_sha256,
        },
    }
