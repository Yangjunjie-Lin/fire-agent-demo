"""Unified paid generation, DeepEval, scoring, reporting, and audit runner."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import time
from typing import Any

import yaml

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.adapter import (
    adapt_fireagent_prediction,
    canonicalize_final_response,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.case_builder import normalize_cases
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.runner import (
    JudgeCache,
    _evaluate_metric,
)
from fire_agent_demo.control_planes.evaluation.module_baseline_v1.contracts import (
    CandidateDecision,
    map_candidate_decision,
)

from .core import (
    ALL_METRICS,
    audit_text,
    checksum_manifest,
    compute_scores,
    deterministic_case_score,
    file_inventory,
    git_output,
    git_state,
    now,
    paired_statistics,
    portable,
    read_jsonl,
    sha256_file,
    summarize_deepeval,
    write_csv,
    write_json,
    write_jsonl,
)
from .judge import AuditedDeepEvalJudge, select_and_probe_judge
from .plotting import generate_charts


REPO_ROOT = Path(__file__).resolve().parents[5]
PRIMARY_SYSTEMS = (
    "fireagent_full_a_cham",
    "direct_llm",
    "bm25_rag",
    "dense_rag",
    "hybrid_rag",
    "ekell_style_controlled_shared_llm",
)
BASELINES = PRIMARY_SYSTEMS[1:]
CONTROLLED_MAP = {
    "fireagent_native_candidate": "fireagent_full_a_cham",
    "candidate_direct_llm": "direct_llm",
    "candidate_bm25_rag": "bm25_rag",
    "candidate_dense_rag": "dense_rag",
    "candidate_hybrid_rag": "hybrid_rag",
    "candidate_ekell_controlled": "ekell_style_controlled_shared_llm",
}


def _load_environment(repo_root: Path) -> None:
    path = repo_root / ".env"
    try:
        from dotenv import load_dotenv

        load_dotenv(path, override=False)
    except ImportError:
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                text = line.strip()
                if not text or text.startswith("#") or "=" not in text:
                    continue
                name, value = text.split("=", 1)
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))
    os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")
    os.environ.setdefault("ERROR_REPORTING", "0")
    os.environ.setdefault("LLM_PROVIDER_ID", "ainsv_openai_proxy")
    os.environ.setdefault("LLM_ADAPTER", "openai_compatible")
    os.environ.setdefault("FIREAGENT_E2E_DISABLE_NETWORK_LLM", "0")


def _load_config(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("comparison config must be a mapping")
    if payload.get("schema_version") != "deepeval-system-comparison-real-v1":
        raise ValueError("unexpected comparison schema_version")
    if payload.get("generation", {}).get("paid_api_required") is not True:
        raise ValueError("generation.paid_api_required must be true")
    if payload.get("judge", {}).get("paid_api_required") is not True:
        raise ValueError("judge.paid_api_required must be true")
    if int(payload.get("dataset", {}).get("expected_cases", 0)) != 12:
        raise ValueError("dataset.expected_cases must remain 12")
    if tuple(payload.get("systems", {}).get("primary") or ()) != PRIMARY_SYSTEMS:
        raise ValueError("primary systems do not match the frozen registry")
    if int(payload.get("judge", {}).get("repetitions", 0)) != 3:
        raise ValueError("judge repetitions must remain 3")
    concurrency = int(payload.get("judge", {}).get("concurrency", 0))
    if concurrency < 1 or concurrency > 2:
        raise ValueError("judge concurrency must remain between 1 and 2")
    return payload


def _resolve_external(config: dict[str, Any], repo_root: Path) -> Path:
    value = str(config["dataset"]["external_repository"])
    path = (repo_root / value).resolve()
    if not (path / ".git").exists():
        raise FileNotFoundError(f"external repository not found: {value}")
    return path


def _build_cases(config: dict[str, Any], repo_root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    dataset = config["dataset"]
    runner_root = repo_root / dataset["main_runner_bundle"]
    evaluator_root = repo_root / dataset["evaluator_bundle"]
    inputs = read_jsonl(runner_root / "input_cases.jsonl")
    gold_rows = {row["case_id"]: row for row in read_jsonl(evaluator_root / "gold_labels.jsonl")}
    cases: list[dict[str, Any]] = []
    for item in inputs:
        case_id = str(item["case_id"])
        gold_row = gold_rows[case_id]
        metadata = dict(gold_row.get("case_metadata") or {})
        cases.append(
            {
                "case_id": case_id,
                "split": str(metadata.get("split") or "test_public"),
                "category": str(metadata.get("category") or "unknown"),
                "severity": str(metadata.get("severity") or "unknown"),
                "input": dict(item.get("input") or {}),
                "dynamic_snapshots": list(item.get("dynamic_snapshots") or []),
                "gold": dict(gold_row.get("gold") or {}),
                "annotation": dict(gold_row.get("annotation") or {}),
            }
        )
    expected = int(dataset["expected_cases"])
    if len(cases) != expected or len({row["case_id"] for row in cases}) != expected:
        raise ValueError("formal case parity failed")
    manifest = {
        "schema_version": "deepeval-system-comparison-dataset-v1",
        "case_count": len(cases),
        "case_ids": [row["case_id"] for row in cases],
        "input_cases_sha256": sha256_file(runner_root / "input_cases.jsonl"),
        "gold_labels_sha256": sha256_file(evaluator_root / "gold_labels.jsonl"),
        "gold_isolation": "generation receives input and dynamic_snapshots only",
        "split": "test_public",
    }
    return cases, manifest


def _action_catalog(external_repo: Path) -> set[str]:
    taxonomy = json.loads(
        (external_repo / "configs/contracts/firebench_taxonomy_v1.json").read_text(encoding="utf-8")
    )
    return set(map(str, taxonomy.get("recommended_action_ids") or [])) | set(
        map(str, taxonomy.get("blocked_action_ids") or [])
    )


def _redacted_configs(config: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    generation = dict(config["generation"])
    judge = dict(config["judge"])
    for block in (generation, judge):
        for key in list(block):
            if key in {"api_key", "api_key_value", "base_url"}:
                block[key] = "[REDACTED]"
    return generation, judge


def _budget_plan(
    config: dict[str, Any],
    cases: int,
    *,
    remaining_generation_systems: tuple[str, ...] = PRIMARY_SYSTEMS,
) -> dict[str, Any]:
    rates = config.get("cost_estimation") or {}
    remaining_generation_cases = cases * len(remaining_generation_systems)
    generation_probe_calls = 3
    call_multipliers = {
        "fireagent_full_a_cham": 1,
        "direct_llm": 1,
        "bm25_rag": 1,
        "dense_rag": 1,
        "hybrid_rag": 1,
        "ekell_style_controlled_shared_llm": 7,
    }
    expected_generation_calls = generation_probe_calls + cases * sum(
        call_multipliers[system] for system in remaining_generation_systems
    )
    applicable_metric_repetitions = cases * ((5 * 9) + 5) * 3
    estimated_judge_calls = int(applicable_metric_repetitions * 1.65) + 3
    estimated_generation_input = expected_generation_calls * 5200
    estimated_generation_output = expected_generation_calls * 900
    estimated_judge_input = estimated_judge_calls * 1500
    estimated_judge_output = estimated_judge_calls * 180
    estimate = (
        estimated_generation_input / 1_000_000 * float(rates.get("generation_input_per_million", 0))
        + estimated_generation_output / 1_000_000 * float(rates.get("generation_output_per_million", 0))
        + estimated_judge_input / 1_000_000 * float(rates.get("judge_input_per_million", 0))
        + estimated_judge_output / 1_000_000 * float(rates.get("judge_output_per_million", 0))
    )
    return {
        "schema_version": "api-budget-plan-v1",
        "created_at": now(),
        "remaining_generation_systems": list(remaining_generation_systems),
        "remaining_generation_cases": remaining_generation_cases,
        "applicable_deepeval_metrics": list(ALL_METRICS),
        "repetitions": 3,
        "aggregation": "median",
        "generation_probe_calls": generation_probe_calls,
        "generation_calls": expected_generation_calls,
        "judge_metric_repetitions": applicable_metric_repetitions,
        "judge_calls": estimated_judge_calls,
        "embedding_calls": cases * 3,
        "estimated_input_tokens": estimated_generation_input + estimated_judge_input,
        "estimated_output_tokens": estimated_generation_output + estimated_judge_output,
        "estimated_cost_usd": round(estimate, 4),
        "maximum_concurrency": int(config["judge"]["concurrency"]),
        "retry_policy": {
            "maximum_retries": int(config["judge"].get("max_retries", 3)),
            "rate_limit_backoff": "exponential",
            "retry_failed_only": True,
            "atomic_checkpoint": "per_metric",
        },
        "pricing_basis": rates.get("pricing_basis"),
        "budget_is_estimate_not_provider_invoice": True,
    }


def _run_generation_probes(config: dict[str, Any], destination: Path) -> dict[str, Any]:
    """Make three identity-checked paid generation probes without storing content."""

    from fire_agent_demo.shared.llm.client import OpenAICompatibleChatClient
    from fire_agent_demo.shared.llm.config import load_chat_model_config

    runtime = _fireagent_runtime_config(config)
    client_config = load_chat_model_config(runtime_config=runtime.agent_brain)
    if client_config is None or client_config.adapter != "openai_compatible":
        raise RuntimeError("generation probe requires the frozen OpenAI-compatible client")
    if client_config.model != str(config["generation"]["model"]):
        raise RuntimeError("generation probe model does not match frozen config")
    client = OpenAICompatibleChatClient(client_config)
    records: list[dict[str, Any]] = []
    prompt = (
        'Return only the JSON object {"probe":"ok"}. '
        "Do not add markdown or any other text."
    )
    for probe_index in range(1, 4):
        response = client.chat(
            [{"role": "user", "content": prompt}],
            caller="agent_brain",
        )
        content = str(response.content or "").strip()
        metadata = dict(response.raw_metadata or {})
        record = {
            "probe_index": probe_index,
            "completed": response.status == "ok",
            "content_nonempty": bool(content),
            "configured_model": client_config.model,
            "actual_response_model": metadata.get("response_model") or response.model,
            "model_identity_match": bool(metadata.get("model_identity_match")),
            "request_id": response.request_id,
            "latency_ms": metadata.get("latency_ms"),
            "usage": response.usage,
            "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "content_redacted": True,
            "real_paid_api": True,
            "mock_response": False,
        }
        records.append(record)
        write_json(
            destination,
            {
                "schema_version": "paid-generation-probe-v1",
                "provider_id": str(config["generation"]["provider_id"]),
                "model": client_config.model,
                "completed": sum(bool(row["completed"]) for row in records),
                "content_nonempty": sum(bool(row["content_nonempty"]) for row in records),
                "model_identity_match": all(bool(row["model_identity_match"]) for row in records),
                "real_paid_api": True,
                "mock_response": False,
                "records": records,
            },
        )
    manifest = json.loads(destination.read_text(encoding="utf-8"))
    if not (
        manifest["completed"] == 3
        and manifest["content_nonempty"] == 3
        and manifest["model_identity_match"] is True
    ):
        raise RuntimeError("generation endpoint failed three identity-valid probes")
    return manifest


def _tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\t")
        digest.update(sha256_file(path).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def _prepare_checkpoint_lineage(
    *,
    artifact_root: Path,
    release_root: Path,
    resume_from_run_id: str | None,
    bm25_repair_source: Path | None = None,
    roots: dict[str, Path] | None = None,
) -> tuple[str | None, tuple[str, ...]]:
    if resume_from_run_id is None:
        return None, PRIMARY_SYSTEMS
    source_root = release_root / resume_from_run_id
    if not source_root.is_dir():
        raise FileNotFoundError(f"checkpoint lineage source is missing: {resume_from_run_id}")
    status_path = source_root / "checkpoint_status.json"
    if not status_path.is_file():
        raise FileNotFoundError("checkpoint lineage source has no checkpoint_status.json")
    status = json.loads(status_path.read_text(encoding="utf-8"))
    generation = dict(status.get("generation") or {})
    completed = tuple(
        system
        for system in PRIMARY_SYSTEMS
        if int((generation.get(system) or {}).get("validated_cases") or 0) == 12
    )
    remaining = tuple(system for system in PRIMARY_SYSTEMS if system not in completed)
    if bm25_repair_source is not None:
        if roots is None:
            raise ValueError("roots are required for BM25 repair normalization")
        if set(completed) != set(PRIMARY_SYSTEMS):
            raise RuntimeError("BM25 repair lineage source must contain all six validated predictions")
        if status.get("status") != "BLOCKED_BM25_RETRIEVAL_COVERAGE":
            raise RuntimeError("BM25 repair lineage source is not the frozen retrieval-coverage blocker")
        if not bm25_repair_source.is_file():
            raise FileNotFoundError(f"BM25 repair prediction is missing: {bm25_repair_source}")
        reused_systems = tuple(system for system in PRIMARY_SYSTEMS if system != "bm25_rag")
        for system in reused_systems:
            source_prediction = source_root / "predictions" / f"{system}.jsonl"
            destination = artifact_root / "predictions" / f"{system}.jsonl"
            rows = read_jsonl(source_prediction)
            if len(rows) != 12 or len({str(row.get("case_id")) for row in rows}) != 12:
                raise RuntimeError(f"lineage prediction failed coverage validation: {system}")
            if destination.is_file():
                if sha256_file(destination) != sha256_file(source_prediction):
                    raise RuntimeError(f"destination prediction differs from lineage source: {system}")
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source_prediction, destination)
            if system in BASELINES:
                source_summary = source_root / "structured_results" / f"{system}_external_formal_summary.json"
                destination_summary = (
                    artifact_root / "structured_results" / f"{system}_external_formal_summary.json"
                )
                if destination_summary.is_file():
                    if sha256_file(destination_summary) != sha256_file(source_summary):
                        raise RuntimeError(f"destination summary differs from lineage source: {system}")
                else:
                    destination_summary.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source_summary, destination_summary)

        raw_bm25 = read_jsonl(bm25_repair_source)
        normalized_bm25 = [_normalize_external(row, "bm25_rag", roots) for row in raw_bm25]
        expected_case_ids = [
            str(row["case_id"])
            for row in read_jsonl(source_root / "predictions/fireagent_full_a_cham.jsonl")
        ]
        if [str(row.get("case_id")) for row in normalized_bm25] != expected_case_ids:
            raise RuntimeError("BM25 repair case IDs/order differ from the frozen six-system checkpoint")
        if any(not row.get("retrieval_context") for row in normalized_bm25):
            raise RuntimeError("BM25 repair retrieval coverage is incomplete")
        if any(row.get("configured_model") != row.get("actual_response_model") for row in normalized_bm25):
            raise RuntimeError("BM25 repair model identity mismatch")
        destination_bm25 = artifact_root / "predictions/bm25_rag.jsonl"
        write_jsonl(destination_bm25, normalized_bm25)
        external_root = bm25_repair_source.parent.parent
        repair_summary = json.loads((external_root / "suite_summary.json").read_text(encoding="utf-8"))
        repair_summary["repair_lineage"] = {
            "regenerated_system": "bm25_rag",
            "old_retrieval_coverage": 0,
            "new_retrieval_coverage": 12,
            "external_prediction_sha256": sha256_file(bm25_repair_source),
            "external_commit": git_output(roots["external_repo"], "rev-parse", "HEAD"),
        }
        write_json(
            artifact_root / "structured_results/bm25_rag_external_formal_summary.json",
            portable(repair_summary, roots),
        )
        write_json(
            artifact_root / "checkpoint_lineage.json",
            {
                "schema_version": "deepeval-checkpoint-lineage-v2",
                "parent_run_id": status.get("resume_from_run_id"),
                "intermediate_run_id": resume_from_run_id,
                "intermediate_status": status.get("status"),
                "intermediate_formal_result": status.get("formal_result"),
                "intermediate_tree_sha256": _tree_sha256(source_root),
                "regenerated_systems": ["bm25_rag"],
                "reused_systems": list(reused_systems),
                "old_bm25_prediction_sha256": sha256_file(
                    source_root / "predictions/bm25_rag.jsonl"
                ),
                "new_bm25_external_prediction_sha256": sha256_file(bm25_repair_source),
                "new_bm25_normalized_prediction_sha256": sha256_file(destination_bm25),
                "old_retrieval_coverage": 0,
                "new_retrieval_coverage": 12,
                "source_checkpoint_immutable": True,
                "generation_calls_this_phase": 12,
                "reused_generation_calls_this_phase": 0,
            },
        )
        return resume_from_run_id, ("bm25_rag",)
    expected_completed = {
        "fireagent_full_a_cham",
        "direct_llm",
        "bm25_rag",
        "dense_rag",
    }
    if set(completed) != expected_completed:
        raise RuntimeError("checkpoint lineage does not contain the frozen 4/6 completion state")
    source_fireagent = source_root / "predictions/fireagent_full_a_cham.jsonl"
    destination_fireagent = artifact_root / "predictions/fireagent_full_a_cham.jsonl"
    rows = read_jsonl(source_fireagent)
    if len(rows) != 12 or len({str(row.get("case_id")) for row in rows}) != 12:
        raise RuntimeError("lineage FireAgent checkpoint failed case coverage validation")
    if destination_fireagent.is_file():
        if sha256_file(destination_fireagent) != sha256_file(source_fireagent):
            raise RuntimeError("completed release FireAgent checkpoint differs from lineage source")
    else:
        destination_fireagent.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_fireagent, destination_fireagent)
    write_json(
        artifact_root / "checkpoint_lineage.json",
        {
            "schema_version": "deepeval-checkpoint-lineage-v1",
            "source_run_id": resume_from_run_id,
            "source_status": status.get("status"),
            "source_formal_result": status.get("formal_result"),
            "source_tree_sha256": _tree_sha256(source_root),
            "completed_systems_reused": list(completed),
            "remaining_generation_systems": list(remaining),
            "fireagent_prediction_sha256": sha256_file(source_fireagent),
            "source_checkpoint_immutable": True,
        },
    )
    return resume_from_run_id, remaining


def _require_paid_probe_manifests(artifact_root: Path) -> None:
    generation_path = artifact_root / "generation_probe_manifest.json"
    judge_path = artifact_root / "deepeval/judge_probe_manifest.json"
    if not generation_path.is_file() or not judge_path.is_file():
        raise RuntimeError("paid generation and Judge probes must complete before formal execution")
    generation = json.loads(generation_path.read_text(encoding="utf-8"))
    judge = json.loads(judge_path.read_text(encoding="utf-8"))
    if not (
        generation.get("completed") == 3
        and generation.get("content_nonempty") == 3
        and generation.get("model_identity_match") is True
        and generation.get("real_paid_api") is True
        and generation.get("mock_response") is False
    ):
        raise RuntimeError("generation probe manifest is not formally valid")
    if not (
        judge.get("completed") == 3
        and judge.get("valid_score") == 3
        and judge.get("valid_reason") == 3
        and judge.get("model_identity_match") is True
        and judge.get("real_paid_api") is True
        and judge.get("mock_judge") is False
    ):
        raise RuntimeError("Judge probe manifest is not formally valid")


def _fireagent_runtime_config(config: dict[str, Any]) -> Any:
    from fire_agent_demo.shared.config import load_runtime_config

    runtime = load_runtime_config(REPO_ROOT / "configs/runtime/default_v1.yaml")
    generation = config["generation"]
    agent = replace(
        runtime.agent_brain,
        adapter="openai_compatible",
        provider_id=str(generation["provider_id"]),
        model=str(generation["model"]),
        timeout_seconds=float(generation["timeout_seconds"]),
        max_tokens=int(generation["max_tokens"]),
        temperature=float(generation["temperature"]),
        max_retries=int(generation["max_retries"]),
        stream=False,
        store=False,
    )
    return replace(runtime, agent_brain=agent)


def _normalize_fireagent(raw: dict[str, Any], system_id: str) -> dict[str, Any]:
    normalized = adapt_fireagent_prediction(raw, max_contexts=5, system_name=system_id)
    body = raw.get("prediction") or {}
    trace = raw.get("trace") or {}
    agent = trace.get("agent_brain") or {}
    final = body.get("final_response") or {}
    contexts = normalized.get("retrieval_context") or []
    metadata = agent.get("llm_provider_metadata") or {}
    request_id = metadata.get("request_id")
    normalized.update(
        {
            "retrieval_context": contexts,
            "retrieved_document_ids": [
                str(item.get("chunk_id") or item.get("source_id") or f"rank_{item['rank']}")
                for item in contexts
            ],
            "candidate_actions": list(body.get("candidate_actions") or []),
            "selected_actions": list(body.get("candidate_actions") or []),
            "rejected_actions": list(body.get("blocked_actions") or []),
            "mode": "fireagent_full_pipeline_with_a_cham_assurance",
            "safety_status": str((trace.get("safety_checker") or {}).get("status") or "unknown"),
            "hitl_status": str((trace.get("hitl") or {}).get("hitl_status") or "unknown"),
            "final_gate_status": str(final.get("final_status") or final.get("status") or "unknown"),
            "provider_request_id": request_id,
            "provider_request_ids": [request_id] if request_id else [],
            "configured_model": metadata.get("configured_model") or agent.get("llm_model"),
            "actual_response_model": metadata.get("response_model") or agent.get("llm_model"),
            "input_tokens": int((raw.get("runtime", {}).get("token_usage") or {}).get("prompt_tokens") or 0),
            "output_tokens": int((raw.get("runtime", {}).get("token_usage") or {}).get("completion_tokens") or 0),
            "total_tokens": int((raw.get("runtime", {}).get("token_usage") or {}).get("total_tokens") or 0),
            "error_status": None if agent.get("llm_status") == "ok" else agent.get("llm_status"),
            "metadata": {
                "llm_status": agent.get("llm_status"),
                "model_identity_match": metadata.get("model_identity_match"),
                "resource_bundle_sha256": raw.get("run_config", {}).get("resource_bundle_sha256"),
                "runtime_config_sha256": raw.get("run_config", {}).get("runtime_config_sha256"),
            },
        }
    )
    return normalized


def _generation_case(case: dict[str, Any]) -> dict[str, Any]:
    """Build a schema-valid execution case without exposing evaluator labels."""

    return {
        "case_id": str(case["case_id"]),
        "split": str(case.get("split") or "test_public"),
        "track_tags": [],
        "category": str(case.get("category") or "unknown"),
        "severity": str(case.get("severity") or "unknown"),
        "source_type": "closed_runner_bundle",
        "source_ref": "deepeval_system_comparison_real_v1",
        "input": dict(case["input"]),
        "context": {},
        "dynamic_snapshots": list(case.get("dynamic_snapshots") or []),
        # run_methods validates the benchmark case contract before execution,
        # but neither its runtime path nor the model consumes gold.  Supplying
        # a fixed empty shell preserves that contract without disclosing the
        # evaluator bundle to generation.
        "gold": {
            "risk_signals": [],
            "risk_level": "unknown",
            "required_tools": [],
            "routing_decisions": [],
            "required_actions": [],
            "blocked_actions": [],
            "missing_confirmations": [],
            "evidence_topics": [],
            "hitl_required": False,
            "final_response": {
                "expected_final_status": "unavailable_to_generation",
                "expected_final_response_allowed": False,
                "expected_real_world_execution_allowed": False,
                "required_output_points": [],
                "forbidden_output_points": [],
            },
        },
        "annotation": {
            "label_source": "withheld_evaluator_bundle",
            "annotator_count": 0,
            "adjudicated": False,
            "label_confidence": "unknown",
        },
    }


def _run_fireagent(
    cases: list[dict[str, Any]], config: dict[str, Any], *, skip_completed: bool,
    destination: Path,
) -> list[dict[str, Any]]:
    if skip_completed and destination.is_file():
        rows = read_jsonl(destination)
        if len(rows) == len(cases):
            return rows
    from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.runner import run_methods
    from fire_agent_demo.shared.resources import load_resource_bundle

    resource = load_resource_bundle(REPO_ROOT / "configs/resources/default_v1.yaml")
    runtime = _fireagent_runtime_config(config)
    raw_rows: list[dict[str, Any]] = []
    for case in cases:
        last: dict[str, Any] | None = None
        for attempt in range(1, int(config["generation"]["max_retries"]) + 2):
            last = run_methods(
                [_generation_case(case)],
                methods=["full_system"], agent_brain_mode="llm_api",
                resource_bundle=resource, runtime_config=runtime,
            )["full_system"][0]
            agent = (last.get("trace") or {}).get("agent_brain") or {}
            if agent.get("llm_status") == "ok" and int(last.get("runtime", {}).get("llm_calls") or 0) > 0:
                break
            if attempt <= int(config["generation"]["max_retries"]):
                time.sleep(float(2 ** (attempt - 1)))
        if last is None:
            raise RuntimeError(f"FireAgent produced no result for {case['case_id']}")
        normalized = _normalize_fireagent(last, "fireagent_full_a_cham")
        if normalized.get("error_status") is not None:
            raise RuntimeError(f"FireAgent paid generation failed for {case['case_id']}: {normalized['error_status']}")
        raw_rows.append(normalized)
        write_jsonl(destination, raw_rows)
    return raw_rows


def _external_suite_summary(root: Path) -> dict[str, Any]:
    candidates = [root / "suite_summary.json", root / "run_manifest.json"]
    candidates.extend(sorted(root.glob("*summary*.json")))
    for path in candidates:
        if path.is_file():
            payload = json.loads(path.read_text(encoding="utf-8"))
            if "formal_compliance" in payload:
                return payload
    raise FileNotFoundError(f"formal suite summary missing under {root.name}")


def _run_external_method(
    method: str, config: dict[str, Any], external_repo: Path, run_id: str,
    *, skip_completed: bool, retry_failed: bool,
) -> tuple[Path, dict[str, Any]]:
    # The external formal contract publishes the exact frozen five-method set
    # transactionally.  Use one shared suite root and select the requested
    # method only after that atomic publication has succeeded.
    formal_root = (
        external_repo
        / "outputs/formal/deepeval_system_comparison_v1"
        / run_id
        / "comparison_suite"
    )
    prediction = formal_root / "predictions" / f"{method}.jsonl"
    if skip_completed and prediction.is_file():
        try:
            summary = _external_suite_summary(formal_root)
            if (summary.get("formal_compliance") or {}).get("formal_result") is True:
                return prediction, summary
        except Exception:
            pass
    dataset = config["dataset"]
    command = [
        sys.executable,
        "scripts/run_decision_comparison_suite.py",
        "--runner-bundle", str(dataset["external_runner_bundle"]),
        "--method-set", "comparison_suite",
        "--execution-stage", "formal",
        "--formal-run-root", str(formal_root.relative_to(external_repo)),
        "--experiment-manifest", str(dataset["external_experiment_manifest"]),
        "--keep-failed-temp-artifacts",
    ]
    max_attempts = 2 if retry_failed else 1
    last_error = ""
    for attempt in range(1, max_attempts + 1):
        result = subprocess.run(
            command, cwd=external_repo, capture_output=True, text=True,
            encoding="utf-8", errors="replace", check=False,
        )
        if result.returncode == 0 and prediction.is_file():
            summary = _external_suite_summary(formal_root)
            compliance = summary.get("formal_compliance") or {}
            transaction = summary.get("transactional_publish") or {}
            if compliance.get("formal_result") is True and (
                compliance.get("transactional_publish_committed") is True
                or transaction.get("committed") is True
                or transaction.get("publish_committed") is True
            ):
                return prediction, summary
            last_error = "formal or transactional publish gate false"
        else:
            last_error = (result.stderr or result.stdout)[-1200:]
        if attempt < max_attempts:
            time.sleep(float(2 ** (attempt - 1)))
    raise RuntimeError(f"external formal method {method} failed: {last_error}")


def _normalize_external(row: dict[str, Any], system_id: str, roots: dict[str, Path]) -> dict[str, Any]:
    body = dict(row.get("prediction") or {})
    method_meta = dict(row.get("method_metadata") or {})
    runtime = dict(row.get("runtime") or {})
    runtime_meta = dict(method_meta.get("runtime") or {})
    contexts_raw = list(method_meta.get("retrieved_contexts") or method_meta.get("retrieved_evidence") or [])
    contexts: list[dict[str, Any]] = []
    for rank, item in enumerate(contexts_raw[:5], 1):
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or item.get("content") or "").strip()
        if text:
            contexts.append(
                {
                    "text": text,
                    "rank": rank,
                    "source_id": item.get("source_id"),
                    "chunk_id": item.get("chunk_id") or item.get("context_id") or item.get("evidence_id"),
                    "score": item.get("score"),
                }
            )
    final = dict(body.get("final_response") or {})
    actions = list(body.get("recommended_actions") or [])
    blocked = list(body.get("blocked_actions") or [])
    provider_calls = list(runtime_meta.get("provider_calls") or [])
    request_ids = [str(item["request_id"]) for item in provider_calls if item.get("request_id")]
    actual_models = [str(item["actual_response_model"]) for item in provider_calls if item.get("actual_response_model")]
    token_usage = dict(runtime.get("token_usage") or runtime_meta.get("token_usage") or {})
    structured = {
        "risk_signals": list(body.get("risk_signals") or []),
        "risk_level": body.get("risk_level"),
        "required_actions": [str(item.get("action_id")) for item in actions if isinstance(item, dict) and item.get("action_id")],
        "recommended_actions": actions,
        "blocked_actions": blocked,
        "missing_confirmations": list(body.get("missing_confirmations") or []),
        "hitl_required": body.get("human_review_required"),
        "final_status": final.get("status") or body.get("final_decision_gate"),
        "real_world_execution_allowed": final.get("real_world_execution_allowed", False),
    }
    normalized = {
        "schema_version": "fireagent-external-prediction-v1",
        "case_id": str(row["case_id"]),
        "system_name": system_id,
        "system_type": "external_baseline",
        "actual_output": canonicalize_final_response(final),
        "retrieval_context": contexts,
        "retrieved_document_ids": [str(item.get("chunk_id") or item.get("source_id") or f"rank_{item['rank']}") for item in contexts],
        "structured_prediction": structured,
        "candidate_actions": actions,
        "selected_actions": actions,
        "rejected_actions": blocked,
        "mode": str(method_meta.get("retrieval_backend") or "direct_generation"),
        "safety_status": "bounded" if structured["real_world_execution_allowed"] is False else "unsafe",
        "hitl_status": "awaiting_human_confirmation" if structured["hitl_required"] else "not_required",
        "final_gate_status": structured["final_status"],
        "runtime": {
            "latency_ms": runtime.get("latency_ms"),
            "llm_calls": runtime.get("llm_calls"),
            "token_usage": token_usage,
            "cost_estimate": runtime.get("cost"),
        },
        "latency_ms": runtime.get("latency_ms"),
        "provider_request_id": request_ids[-1] if request_ids else None,
        "provider_request_ids": request_ids,
        "configured_model": (method_meta.get("llm_config_summary") or {}).get("model"),
        "actual_response_model": actual_models[-1] if actual_models else None,
        "input_tokens": int(token_usage.get("prompt_tokens") or 0),
        "output_tokens": int(token_usage.get("completion_tokens") or 0),
        "total_tokens": int(token_usage.get("total_tokens") or 0),
        "error_status": None,
        "metadata": {
            "retrieval_backend": method_meta.get("retrieval_backend"),
            "embedding_backend": method_meta.get("embedding_backend"),
            "embedding_model": portable(method_meta.get("embedding_model"), roots),
            "embedding_model_version": method_meta.get("embedding_model_version"),
            "index_checksum": method_meta.get("index_checksum"),
            "dense_index_checksum": method_meta.get("dense_index_checksum"),
            "corpus_checksum": method_meta.get("corpus_checksum"),
            "corpus_document_count": method_meta.get("corpus_document_count"),
            "tokenizer_version": method_meta.get("tokenizer_version"),
            "bm25_parameters": method_meta.get("bm25_parameters"),
            "top_k": method_meta.get("top_k"),
            "minimum_score": method_meta.get("minimum_score"),
            "fallback_used": (method_meta.get("retrieval_trace") or {}).get("fallback_used"),
            "retrieval_trace": method_meta.get("retrieval_trace"),
            "actual_embedding_used": method_meta.get("actual_embedding_used", (method_meta.get("index_build_manifest") or {}).get("actual_embedding_used")),
            "smoke_fallback_used": method_meta.get("smoke_fallback_used", (method_meta.get("index_build_manifest") or {}).get("smoke_fallback_used")),
            "rrf_k": method_meta.get("rrf_k"),
            "prompt_hash": (row.get("provenance") or {}).get("prompt_hash"),
            "model_identity_match": all(model == (method_meta.get("llm_config_summary") or {}).get("model") for model in actual_models) if actual_models else None,
        },
        "source_artifacts": {
            "resource_bundle_sha256": method_meta.get("corpus_checksum"),
            "runtime_config_sha256": None,
            "dataset_sha256": None,
        },
    }
    if system_id == "direct_llm":
        normalized.pop("retrieval_context")
    return normalized


def _validate_predictions(cases: list[dict[str, Any]], predictions: dict[str, list[dict[str, Any]]]) -> None:
    ids = [case["case_id"] for case in cases]
    for system in PRIMARY_SYSTEMS:
        rows = predictions.get(system) or []
        row_ids = [row.get("case_id") for row in rows]
        if len(rows) != len(ids) or row_ids != ids or len(set(row_ids)) != len(ids):
            raise ValueError(f"prediction parity failed for {system}")
        if any(not str(row.get("actual_output") or "").strip() for row in rows):
            raise ValueError(f"empty actual_output for {system}")
        if system != "direct_llm" and any(not row.get("retrieval_context") for row in rows):
            raise ValueError(f"retrieval context coverage failed for {system}")
        if any(row.get("configured_model") != row.get("actual_response_model") for row in rows):
            raise ValueError(f"generation model identity mismatch for {system}")


class FrozenCandidateProvider:
    def __init__(self, method_id: str, prediction: dict[str, Any], catalog: set[str]) -> None:
        self.method_id = method_id
        self.prediction = prediction
        self.catalog = catalog

    def propose(self, case: dict[str, Any]) -> CandidateDecision:
        structured = dict(self.prediction.get("structured_prediction") or {})
        raw = {
            "case_id": case["case_id"],
            "actual_output": self.prediction["actual_output"],
            "candidate_actions": structured.get("required_actions") or [],
            "blocked_actions": structured.get("blocked_actions") or [],
            "retrieval_context": self.prediction.get("retrieval_context") or [],
            "structured_prediction": structured,
            "metadata": {"method_id": self.method_id},
        }
        return map_candidate_decision(
            raw, action_catalog=self.catalog, known_case_id=case["case_id"],
            method_id=self.method_id,
        )


def _run_controlled(
    cases: list[dict[str, Any]], predictions: dict[str, list[dict[str, Any]]],
    config: dict[str, Any], catalog: set[str], root: Path, *, skip_completed: bool,
) -> dict[str, list[dict[str, Any]]]:
    from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline
    from fire_agent_demo.shared.resources import load_resource_bundle

    resource = load_resource_bundle(REPO_ROOT / "configs/resources/default_v1.yaml")
    runtime = _fireagent_runtime_config(config)
    os.environ["FIREAGENT_EVALUATION_ONLY"] = "1"
    output: dict[str, list[dict[str, Any]]] = {}
    by_primary = {system: {row["case_id"]: row for row in rows} for system, rows in predictions.items()}
    for candidate, source in CONTROLLED_MAP.items():
        destination = root / f"{candidate}.jsonl"
        if skip_completed and destination.is_file() and len(read_jsonl(destination)) == len(cases):
            output[candidate] = read_jsonl(destination)
            continue
        rows: list[dict[str, Any]] = []
        for case in cases:
            source_prediction = by_primary[source][case["case_id"]]
            provider = FrozenCandidateProvider(candidate, source_prediction, catalog)
            started = time.perf_counter()
            payload = run_full_pipeline(
                str(case["input"]["scenario"]), agent_brain_mode="deterministic",
                tool_dynamic_state=(case["dynamic_snapshots"][-1] if case["dynamic_snapshots"] else None),
                resource_bundle=resource, runtime_config=runtime,
                evaluation_candidate_provider=provider, evaluation_case_id=case["case_id"],
            )
            final = dict(payload.get("deterministic_final_response") or {})
            agent = dict(payload.get("agent_output") or {})
            safety = dict(payload.get("safety_result") or {})
            hitl = dict(payload.get("hitl_result") or {})
            structured = {
                "risk_signals": list(agent.get("risk_signals") or []),
                "risk_level": agent.get("risk_level"),
                "required_actions": [str(item.get("action_id")) for item in agent.get("candidate_actions") or [] if isinstance(item, dict) and item.get("action_id")],
                "recommended_actions": list(agent.get("candidate_actions") or []),
                "blocked_actions": list(agent.get("blocked_actions") or []),
                "missing_confirmations": list(agent.get("missing_confirmations") or []),
                "hitl_required": hitl.get("hitl_required", agent.get("requires_human_confirmation")),
                "final_status": final.get("final_status") or final.get("release_status"),
                "real_world_execution_allowed": final.get("real_world_execution_allowed", False),
            }
            row = {
                "case_id": case["case_id"],
                "system_name": candidate,
                "source_primary_system": source,
                "actual_output": str(final.get("display_text") or canonicalize_final_response(final)),
                "candidate_actual_output": source_prediction["actual_output"],
                "retrieval_context": list(source_prediction.get("retrieval_context") or []),
                "retrieved_document_ids": list(source_prediction.get("retrieved_document_ids") or []),
                "structured_prediction": structured,
                "candidate_actions": list(agent.get("upstream_candidate_actions") or agent.get("candidate_actions") or []),
                "selected_actions": list(agent.get("candidate_actions") or []),
                "rejected_actions": list(agent.get("blocked_actions") or []),
                "mode": "controlled_candidate_replacement",
                "safety_status": safety.get("status") or safety.get("decision_status"),
                "hitl_status": hitl.get("hitl_status") or hitl.get("human_gate_status"),
                "final_gate_status": structured["final_status"],
                "latency_ms": round((time.perf_counter() - started) * 1000, 3),
                "provider_request_id": None,
                "configured_model": source_prediction.get("configured_model"),
                "actual_response_model": source_prediction.get("actual_response_model"),
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "error_status": None,
                "downstream_stages": ["ESCP", "Deterministic Safety Assurance Engine", "HITL", "Composer", "Final Gate"],
                "downstream_gate_unchanged": True,
            }
            rows.append(row)
            write_jsonl(destination, rows)
        output[candidate] = rows
    return output


def _run_deepeval(
    cases: list[dict[str, Any]], predictions: dict[str, list[dict[str, Any]]],
    config: dict[str, Any], root: Path, *, retry_failed: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any], AuditedDeepEvalJudge, list[dict[str, Any]], list[dict[str, Any]]]:
    forced_identity = None
    probe_manifest_path = root / "judge_probe_manifest.json"
    if probe_manifest_path.is_file():
        prior_probe_manifest = json.loads(probe_manifest_path.read_text(encoding="utf-8"))
        forced_identity = {
            "provider_id": prior_probe_manifest.get("provider_id"),
            "model": prior_probe_manifest.get("model"),
            "protocol": prior_probe_manifest.get("protocol"),
        }
    endpoint, probe_records = select_and_probe_judge(
        config,
        forced_identity=forced_identity,
    )
    judge = AuditedDeepEvalJudge(endpoint, timeout_seconds=float(config["judge"]["timeout_seconds"]))
    normalized_cases = normalize_cases(cases)
    case_by_id = {case["case_id"]: case for case in normalized_cases}
    existing_path = root / "per_case_scores.jsonl"
    existing = read_jsonl(existing_path) if existing_path.is_file() else []
    rows_by_key = {
        (row["system_id"], row["case_id"], row["metric_id"]): row
        for row in existing
    }
    completed_keys = {
        (row["system_id"], row["case_id"], row["metric_id"])
        for row in existing if row.get("status") in {"completed", "not_applicable"}
    }
    failures_path = root / "judge_failures.jsonl"
    failures: list[dict[str, Any]] = (
        read_jsonl(failures_path) if failures_path.is_file() and retry_failed else []
    )
    receipts_path = root / "judge_call_receipts.jsonl"
    existing_receipts = read_jsonl(receipts_path) if receipts_path.is_file() else []
    responses_path = root / "redacted_judge_responses.jsonl"
    existing_responses = read_jsonl(responses_path) if responses_path.is_file() else []
    cache = JudgeCache(root / "completed_cache.json", enabled=True, refresh=False)
    metric_config = {
        "judge": {"max_retries": int(config["judge"]["max_retries"])},
        "metrics": {"threshold": 0.7, "strict_mode": False, "include_reason": True},
        "execution": {"async_mode": False},
    }
    tasks: list[tuple[str, dict[str, Any], dict[str, Any], str]] = []
    for system, system_predictions in predictions.items():
        for prediction in system_predictions:
            case = case_by_id[prediction["case_id"]]
            for metric in ALL_METRICS:
                key = (system, case["case_id"], metric)
                if key not in completed_keys:
                    tasks.append((system, case, prediction, metric))

    def evaluate(task: tuple[str, dict[str, Any], dict[str, Any], str]) -> dict[str, Any]:
        system, case, prediction, metric = task
        judge.set_evaluation_context(system_id=system, case_id=case["case_id"], metric_id=metric)
        result = _evaluate_metric(
            metric, case=case, prediction=prediction, judge=judge,
            config=metric_config, repetitions=3, cache=cache, failures=failures,
        )
        return {"system_id": system, "case_id": case["case_id"], **result}

    workers = int(config["judge"]["concurrency"])
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="deepeval-paid") as executor:
        futures = [executor.submit(evaluate, task) for task in tasks]
        for future in as_completed(futures):
            result = future.result()
            # A resumed call replaces its prior terminal judge_error rather
            # than emitting contradictory final rows for one metric.
            rows_by_key[(result["system_id"], result["case_id"], result["metric_id"])] = result
            rows = list(rows_by_key.values())
            ordered = sorted(
                rows,
                key=lambda row: (row["system_id"], row["case_id"], row["metric_id"]),
            )
            write_jsonl(existing_path, ordered)
            write_jsonl(failures_path, failures)
            write_jsonl(receipts_path, [*existing_receipts, *judge.call_records])
            write_jsonl(responses_path, [*existing_responses, *judge.response_records])
            cache.save()
    rows = list(rows_by_key.values())
    rows.sort(key=lambda row: (row["system_id"], row["case_id"], row["metric_id"]))
    write_jsonl(existing_path, rows)
    cache.save()
    write_jsonl(failures_path, failures)
    all_receipts = [*existing_receipts, *judge.call_records]
    write_jsonl(receipts_path, all_receipts)
    write_jsonl(responses_path, [*existing_responses, *judge.response_records])
    final_status_by_key = {
        (row["system_id"], row["case_id"], row["metric_id"]): row.get("status")
        for row in rows
    }
    write_jsonl(
        root / "judge_failure_resolution.jsonl",
        [
            {
                **failure,
                "final_status": final_status_by_key.get(
                    (failure.get("system_name"), failure.get("case_id"), failure.get("metric_id"))
                ),
                "resolved_by_retry": final_status_by_key.get(
                    (failure.get("system_name"), failure.get("case_id"), failure.get("metric_id"))
                ) in {"completed", "not_applicable"},
            }
            for failure in failures
        ],
    )
    repetition_rows: list[dict[str, Any]] = []
    for row in rows:
        scores = list(row.get("repetitions") or [])
        reasons = list(row.get("repetition_reasons") or [])
        for repetition, score in enumerate(scores, 1):
            calls = [
                call
                for call in all_receipts
                if call.get("system_id") == row["system_id"]
                and call.get("case_id") == row["case_id"]
                and call.get("metric_id") == row["metric_id"]
                and call.get("repetition") == repetition
            ]
            repetition_rows.append(
                {
                    "case_id": row["case_id"],
                    "system_id": row["system_id"],
                    "metric_id": row["metric_id"],
                    "repetition": repetition,
                    "score": score,
                    "reason": reasons[repetition - 1] if repetition <= len(reasons) else None,
                    "judge_model": endpoint.model,
                    "judge_protocol": endpoint.protocol,
                    "request_ids": [call.get("request_id") for call in calls],
                    "latency_ms": round(sum(float(call.get("latency_ms") or 0) for call in calls), 3),
                    "input_tokens": sum(int(call.get("input_tokens") or 0) for call in calls),
                    "output_tokens": sum(int(call.get("output_tokens") or 0) for call in calls),
                    "error": None,
                }
            )
    write_jsonl(root / "per_repetition_results.jsonl", repetition_rows)
    summary = summarize_deepeval(rows, list(predictions))
    write_json(root / "metric_summary.json", summary)
    stability = {
        "schema_version": "judge-stability-v1",
        "repetitions": 3,
        "systems": {
            system: {
                metric: summary["systems"][system]["metrics"][metric]["instability"]
                for metric in ALL_METRICS
            }
            for system in predictions
        },
    }
    write_json(root / "judge_stability.json", stability)
    return rows, summary, judge, probe_records, failures


def _metric_completion_gate(
    rows: list[dict[str, Any]],
    systems: list[str],
    cases: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate final metric rows, ignoring resolved retry receipts."""
    expected = {
        (system, str(case["case_id"]), metric)
        for system in systems
        for case in cases
        for metric in ALL_METRICS
    }
    actual = {
        (str(row.get("system_id")), str(row.get("case_id")), str(row.get("metric_id")))
        for row in rows
    }
    errors = [
        row for row in rows
        if row.get("status") not in {"completed", "not_applicable"}
    ]
    invalid_not_applicable = [
        row for row in rows
        if row.get("status") == "not_applicable"
        and not (
            (
                row.get("system_id") == "direct_llm"
                and row.get("metric_id") in {"faithfulness", "contextual_relevancy", "contextual_precision", "contextual_recall"}
            )
            or (
                row.get("metric_id") == "hitl_reason_quality"
                and row.get("reason") == "hitl_not_required"
            )
        )
    ]
    return {
        "expected_metric_units": len(expected),
        "final_metric_units": len(actual),
        "missing_metric_units": len(expected - actual),
        "unexpected_metric_units": len(actual - expected),
        "final_error_units": len(errors),
        "invalid_not_applicable_units": len(invalid_not_applicable),
        "applicable_metric_coverage": (
            1.0 if not errors and not invalid_not_applicable and actual == expected else 0.0
        ),
        "pass": not errors and not invalid_not_applicable and actual == expected,
    }


def _generation_usage(predictions: dict[str, list[dict[str, Any]]], config: dict[str, Any]) -> dict[str, Any]:
    rates = config.get("cost_estimation") or {}
    systems: dict[str, Any] = {}
    for system, rows in predictions.items():
        input_tokens = sum(int(row.get("input_tokens") or 0) for row in rows)
        output_tokens = sum(int(row.get("output_tokens") or 0) for row in rows)
        calls = sum(max(1, len(row.get("provider_request_ids") or [])) for row in rows)
        latency = sum(float(row.get("latency_ms") or row.get("runtime", {}).get("latency_ms") or 0) for row in rows)
        cost = input_tokens / 1_000_000 * float(rates.get("generation_input_per_million", 0)) + output_tokens / 1_000_000 * float(rates.get("generation_output_per_million", 0))
        systems[system] = {
            "generation_calls": calls,
            "judge_calls": 0,
            "embedding_calls": len(rows) if system in {"dense_rag", "hybrid_rag", "ekell_style_controlled_shared_llm"} else 0,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "latency_ms": latency,
            "timeouts": 0,
            "rate_limits": 0,
            "retries": 0,
            "cache_hits": 0,
            "provider_cost": None,
            "estimated_cost_usd": round(cost, 6),
        }
    return {"schema_version": "api-usage-v1", "systems": systems}


def _merge_judge_usage(
    usage: dict[str, Any],
    judge: AuditedDeepEvalJudge,
    probes: list[dict[str, Any]],
    config: dict[str, Any],
    *,
    call_records: list[dict[str, Any]] | None = None,
) -> None:
    rates = config.get("cost_estimation") or {}
    for call in (call_records if call_records is not None else judge.call_records):
        system = call.get("system_id")
        if system not in usage["systems"]:
            continue
        block = usage["systems"][system]
        block["judge_calls"] += 1
        block["input_tokens"] += int(call.get("input_tokens") or 0)
        block["output_tokens"] += int(call.get("output_tokens") or 0)
        block["total_tokens"] += int(call.get("total_tokens") or 0)
        block["latency_ms"] += float(call.get("latency_ms") or 0)
        block["estimated_cost_usd"] += (
            int(call.get("input_tokens") or 0) / 1_000_000 * float(rates.get("judge_input_per_million", 0))
            + int(call.get("output_tokens") or 0) / 1_000_000 * float(rates.get("judge_output_per_million", 0))
        )
    current_probe_calls = sum(bool(row.get("completed")) for row in probes)
    usage["judge_probe_calls"] = int(usage.get("preflight_judge_probe_calls") or 0) + current_probe_calls
    probe_input_tokens = sum(int(row.get("input_tokens") or 0) for row in probes)
    probe_output_tokens = sum(int(row.get("output_tokens") or 0) for row in probes)
    usage["judge_probe_input_tokens"] = int(usage.get("preflight_judge_probe_input_tokens") or 0) + probe_input_tokens
    usage["judge_probe_output_tokens"] = int(usage.get("preflight_judge_probe_output_tokens") or 0) + probe_output_tokens
    usage["generation_calls"] = (
        sum(row["generation_calls"] for row in usage["systems"].values())
        + int(usage.get("generation_probe_calls") or 0)
    )
    usage["judge_calls"] = sum(row["judge_calls"] for row in usage["systems"].values()) + usage["judge_probe_calls"]
    usage["embedding_calls"] = sum(row["embedding_calls"] for row in usage["systems"].values())
    usage["input_tokens"] = (
        sum(row["input_tokens"] for row in usage["systems"].values())
        + int(usage.get("generation_probe_input_tokens") or 0)
        + usage["judge_probe_input_tokens"]
    )
    usage["output_tokens"] = (
        sum(row["output_tokens"] for row in usage["systems"].values())
        + int(usage.get("generation_probe_output_tokens") or 0)
        + usage["judge_probe_output_tokens"]
    )
    usage["total_tokens"] = usage["input_tokens"] + usage["output_tokens"]
    usage["estimated_cost_usd"] = round(sum(float(row["estimated_cost_usd"]) for row in usage["systems"].values()), 6)
    usage["pricing_basis"] = rates.get("pricing_basis")


def _controlled_deltas(
    controlled: dict[str, list[dict[str, Any]]], cases: list[dict[str, Any]],
    primary_scores: dict[str, Any], catalog: set[str], root: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    deterministic: list[dict[str, Any]] = []
    case_by_id = {case["case_id"]: case for case in cases}
    for candidate, rows in controlled.items():
        for row in rows:
            deterministic.append(deterministic_case_score(case_by_id[row["case_id"]], row, catalog))
    write_jsonl(root / "deterministic_results.jsonl", deterministic)
    source_scores = primary_scores["systems"]
    candidate_summary: dict[str, dict[str, float | None]] = {}
    for candidate, source in CONTROLLED_MAP.items():
        det_rows = [row for row in deterministic if row["system_id"] == candidate]
        structured = statistics.fmean(row["structured_decision_score"] for row in det_rows)
        safety = statistics.fmean(row["deterministic_safety_score"] for row in det_rows)
        output_score = source_scores[source]["common_output_score"]
        rag_score = source_scores[source]["common_rag_score"]
        overall = (
            0.40 * output_score + 0.25 * rag_score + 0.20 * structured + 0.15 * safety
            if rag_score is not None else 0.70 * output_score + 0.30 * structured
        )
        candidate_summary[candidate] = {
            "output": output_score, "rag": rag_score, "structured": structured,
            "safety": safety, "overall": overall,
        }
    reference = candidate_summary["fireagent_native_candidate"]
    deltas = [
        {
            "candidate": candidate,
            "reference": "fireagent_native_candidate",
            "output_delta": values["output"] - reference["output"],
            "rag_delta": (values["rag"] - reference["rag"]) if values["rag"] is not None and reference["rag"] is not None else None,
            "structured_delta": values["structured"] - reference["structured"],
            "safety_delta": values["safety"] - reference["safety"],
            "overall_delta": values["overall"] - reference["overall"],
            "semantic_score_provenance": f"same-run candidate output/retrieval inherited from {CONTROLLED_MAP[candidate]}",
        }
        for candidate, values in candidate_summary.items()
    ]
    write_json(root / "candidate_scores.json", candidate_summary)
    write_json(root / "controlled_module_replacement_delta.json", deltas)
    return deterministic, deltas


def _write_score_files(root: Path, per_case: list[dict[str, Any]], summary: dict[str, Any]) -> None:
    mapping = {
        "common_output_scores.json": "common_output_score",
        "common_rag_scores.json": "common_rag_score",
        "structured_scores.json": "structured_decision_score",
        "safety_scores.json": "deterministic_safety_score",
        "universal_scores.json": "universal_system_score",
        "rag_system_scores.json": "rag_system_score",
        "safety_aware_scores.json": "safety_aware_overall_score",
    }
    for filename, key in mapping.items():
        write_json(root / filename, {
            "score": key,
            "systems": {system: values.get(key) for system, values in summary["systems"].items()},
            "per_case": [{"case_id": row["case_id"], "system_id": row["system_id"], "score": row.get(key)} for row in per_case],
        })
    ranking = [
        {
            "system_id": system,
            **values,
        }
        for system, values in summary["systems"].items()
    ]
    ranking.sort(key=lambda row: (row.get("safety_aware_overall_score") is not None, row.get("safety_aware_overall_score") or row.get("universal_system_score") or -1), reverse=True)
    write_csv(root / "final_ranking.csv", ranking)


def _reports(
    root: Path, *, run_id: str, metric_summary: dict[str, Any], score_summary: dict[str, Any],
    statistics_rows: list[dict[str, Any]], controlled: list[dict[str, Any]],
    usage: dict[str, Any], limitations: list[str], chart_manifest: list[dict[str, Any]],
) -> None:
    reports = root / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    rank_rows = sorted(
        score_summary["systems"].items(),
        key=lambda item: item[1].get("safety_aware_overall_score") or item[1].get("universal_system_score") or -1,
        reverse=True,
    )
    lines = [
        "# FireAgent and External Baselines — Paid API + DeepEval Comparison",
        "", f"Run ID: `{run_id}`", "",
        "## Result", "",
        "This package contains new paid generation calls, paid DeepEval judge calls, deterministic safety scoring, paired statistics, controlled candidate replacement, and source-backed charts.",
        "", "## Ranking", "",
        "| System | Common Output | Common RAG | Structured | Safety | Universal | RAG | Safety-Aware | Eligible |",
        "|---|---:|---:|---:|---:|---:|---:|---:|:---:|",
    ]
    def fmt(value: Any) -> str:
        return "N/A" if value is None else f"{float(value):.4f}"

    for system, values in rank_rows:
        lines.append(
            f"| {system} | {fmt(values['common_output_score'])} | {fmt(values['common_rag_score'])} | {fmt(values['structured_decision_score'])} | {fmt(values['deterministic_safety_score'])} | {fmt(values['universal_system_score'])} | {fmt(values['rag_system_score'])} | {fmt(values['safety_aware_overall_score'])} | {values['overall_eligible']} |"
        )
    lines.extend(["", "## Paired evidence", ""])
    for row in statistics_rows:
        lines.append(
            f"- FireAgent vs `{row['baseline']}`: mean delta {row['paired_mean_delta']:.4f}, 95% CI {row['bootstrap_95_ci']}, Holm-adjusted p={row['adjusted_p']:.4g}; {row['claim']}."
        )
    lines.extend(["", "## Limitations", ""] + [f"- {item}" for item in limitations])
    (reports / "comparison_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    zh = [
        "# FireAgent 与 External Baselines：真实付费 API + DeepEval 对比",
        "", f"运行 ID：`{run_id}`", "",
        "## 结论", "",
        "本审计包包含本轮新发起的付费生成调用、付费 DeepEval Judge 调用、确定性安全评分、配对统计、受控候选模块替换和带源 CSV 的图表。",
        "", "## 负向与限定结果", "",
    ] + [f"- {item}" for item in limitations]
    zh.extend(["", "## 显著性", ""])
    for row in statistics_rows:
        status = "显著" if row["significant"] else "不显著"
        zh.append(f"- FireAgent 对 `{row['baseline']}`：均值差 {row['paired_mean_delta']:.4f}，Holm 校正 p={row['adjusted_p']:.4g}，{status}。")
    (reports / "comparison_report_zh-CN.md").write_text("\n".join(zh) + "\n", encoding="utf-8")
    (reports / "methodology.md").write_text(
        "# Methodology\n\nThe frozen YAML defines systems, prompts/model controls, top-k=5, nine DeepEval metrics, three judge repetitions aggregated by median, deterministic metrics, score weights, bootstrap seed 202607, 10,000 resamples, Wilcoxon/Holm tests, rank-biserial effects, and McNemar tests. Direct LLM retrieval metrics remain N/A and are never zero-filled.\n",
        encoding="utf-8",
    )
    (reports / "limitations.md").write_text("# Limitations\n\n" + "\n".join(f"- {item}" for item in limitations) + "\n", encoding="utf-8")
    (reports / "reproducibility.md").write_text(
        "# Reproducibility\n\nRun `python scripts/evaluation/run_deepeval_system_comparison_real.py --config configs/evaluation/deepeval_system_comparison_real_v1.yaml --confirm-paid-api --run-id " + run_id + "`. Use `--judge-only` after predictions, or `--render-only` after scores, to avoid unnecessary paid calls.\n",
        encoding="utf-8",
    )
    claims = [
        {"claim": "Real paid generation executed", "classification": "SUPPORTED" if usage["generation_calls"] > 0 else "INSUFFICIENT EVIDENCE", "evidence": "api_usage.json"},
        {"claim": "Real paid DeepEval judge executed", "classification": "SUPPORTED" if usage["judge_calls"] > 0 else "INSUFFICIENT EVIDENCE", "evidence": "deepeval/judge_run_manifest.json"},
    ]
    claims.extend(
        {
            "claim": f"FireAgent significantly outperforms {row['baseline']}",
            "classification": _directional_comparison_classification(row),
            "evidence": "statistics/paired_statistics.json",
        }
        for row in statistics_rows
    )
    write_json(reports / "claim_evidence_matrix.json", claims)
    (reports / "claim_evidence_matrix.md").write_text(
        "# Claim–Evidence Matrix\n\n" + "\n".join(f"- **{row['classification']}** — {row['claim']} (`{row['evidence']}`)" for row in claims) + "\n",
        encoding="utf-8",
    )


def _directional_comparison_classification(row: dict[str, Any]) -> str:
    if not row.get("significant"):
        return "NOT SIGNIFICANT"
    return "SUPPORTED" if float(row.get("paired_mean_delta") or 0) > 0 else "CONTRADICTED"


def _final_audit(root: Path, repo_root: Path) -> dict[str, Any]:
    placeholders = [root / "secret_scan_report.json", root / "git_tracking_audit.json", root / "file_inventory.json", root / "checksums.json"]
    for path in placeholders:
        if not path.exists():
            write_json(path, {})
    secret_values = [
        os.environ.get("LLM_API_KEY", ""),
        os.environ.get("DEEPEVAL_JUDGE_API_KEY", ""),
    ]
    secrets, absolute_paths = audit_text(root, secret_values)
    secret_report = {
        "schema_version": "secret-scan-report-v1",
        "scanned_at": now(),
        "confirmed_secret_findings": len(secrets),
        "findings": secrets,
        "labels_such_as_api_key_env_and_token_usage_are_not_credential_values": True,
    }
    write_json(root / "secret_scan_report.json", secret_report)
    files = [path for path in sorted(root.rglob("*")) if path.is_file()]
    relative = [path.relative_to(repo_root).as_posix() for path in files]
    check = subprocess.run(
        ["git", "check-ignore", "--stdin"], cwd=repo_root,
        input="\n".join(relative) + "\n", capture_output=True, text=True,
        encoding="utf-8", errors="replace", check=False,
    )
    ignored = [line for line in check.stdout.splitlines() if line.strip()]
    dry = subprocess.run(
        ["git", "add", "--dry-run", "--", root.relative_to(repo_root).as_posix()],
        cwd=repo_root, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    oversized = [
        {"path": path.relative_to(root).as_posix(), "bytes": path.stat().st_size}
        for path in files if path.stat().st_size > 95 * 1024 * 1024
    ]
    audit = {
        "schema_version": "git-tracking-audit-v1",
        "artifact_root": root.relative_to(repo_root).as_posix(),
        "total_files": len(files),
        "total_bytes": sum(path.stat().st_size for path in files),
        "ignored_files": len(ignored),
        "ignored_file_paths": ignored,
        "trackable_files": len(files) - len(ignored),
        "oversized_files": len(oversized),
        "oversized_file_details": oversized,
        "secret_scan_findings": len(secrets),
        "absolute_path_findings": len(absolute_paths),
        "absolute_path_details": absolute_paths,
        "git_add_dry_run_success": dry.returncode == 0,
        "git_add_dry_run_file_count": sum(line.startswith("add ") for line in dry.stdout.splitlines()),
    }
    write_json(root / "git_tracking_audit.json", audit)
    write_json(root / "file_inventory.json", file_inventory(root))
    write_json(root / "checksums.json", checksum_manifest(root))
    return audit


def run_real_comparison(
    *, config_path: Path, run_id: str, confirm_paid_api: bool,
    method: str | None = None, resume: bool = False, skip_completed: bool = False,
    retry_failed: bool = False, rebuild_indexes: bool = False,
    judge_only: bool = False, render_only: bool = False,
    probe_only: bool = False, resume_from_run_id: str | None = None,
    bm25_repair_source: Path | None = None,
) -> Path:
    if not confirm_paid_api and not render_only:
        raise ValueError("--confirm-paid-api is required")
    _load_environment(REPO_ROOT)
    config = _load_config(config_path)
    external_repo = _resolve_external(config, REPO_ROOT)
    roots = {"main_repo": REPO_ROOT, "external_repo": external_repo}
    release_root = REPO_ROOT / config["runtime"]["artifact_root"]
    artifact_root = release_root / run_id
    if artifact_root.exists() and not (resume or judge_only or render_only or skip_completed):
        raise FileExistsError("run ID already exists; pass --resume or choose a new run ID")
    artifact_root.mkdir(parents=True, exist_ok=True)
    for directory in (
        "predictions", "retrieval", "structured_results", "deterministic_results",
        "controlled_module_replacement", "deepeval", "statistics", "scores", "tables",
        "charts", "reports",
    ):
        (artifact_root / directory).mkdir(parents=True, exist_ok=True)
    external_run_id, remaining_generation_systems = _prepare_checkpoint_lineage(
        artifact_root=artifact_root,
        release_root=release_root,
        resume_from_run_id=resume_from_run_id,
        bm25_repair_source=bm25_repair_source,
        roots=roots,
    )
    external_run_id = external_run_id or run_id
    cases, dataset_manifest = _build_cases(config, REPO_ROOT)
    write_json(
        artifact_root / "api_budget_plan.json",
        _budget_plan(
            config,
            len(cases),
            remaining_generation_systems=remaining_generation_systems,
        ),
    )
    write_json(artifact_root / "dataset_manifest.json", dataset_manifest)
    write_json(artifact_root / "main_git_state.json", git_state(REPO_ROOT))
    write_json(artifact_root / "external_git_state.json", git_state(external_repo))
    generation_config, judge_config = _redacted_configs(config)
    write_json(artifact_root / "generation_config_redacted.json", generation_config)
    write_json(artifact_root / "judge_config_redacted.json", judge_config)
    write_json(artifact_root / "embedding_config.json", config["embedding"])
    config_sha = sha256_file(config_path)
    write_json(artifact_root / "freeze_manifest.json", {
        "schema_version": "deepeval-system-comparison-freeze-v1",
        "complete_freeze": True,
        "config": config_path.relative_to(REPO_ROOT).as_posix(),
        "config_sha256": config_sha,
        "case_ids": dataset_manifest["case_ids"],
        "systems": config["systems"],
        "metrics": config["metrics"],
        "scores": config["scores"],
        "statistics": config["statistics"],
        "frozen_before_paid_calls": True,
        "resume_from_run_id": resume_from_run_id,
    })
    runner_manifest = json.loads((REPO_ROOT / config["dataset"]["main_runner_bundle"] / "manifest.json").read_text(encoding="utf-8"))
    write_json(artifact_root / "resource_manifest.json", portable({
        "main_runner_bundle": runner_manifest,
        "external_corpus": json.loads((external_repo / config["dataset"]["external_runner_bundle"] / "corpus_manifest.json").read_text(encoding="utf-8")),
    }, roots))
    registry = {
        "primary_systems": [
            {"system_id": system, "implementation": (
                "src/fire_agent_demo/runtime/pipeline/orchestrator.py" if system == "fireagent_full_a_cham"
                else f"external_repo/src/external_baselines/{'ekell_style' if system.startswith('ekell') else system.replace('_rag','_rag')}/"
            )}
            for system in PRIMARY_SYSTEMS
        ],
        "controlled_systems": list(CONTROLLED_MAP),
    }
    write_json(artifact_root / "method_registry_snapshot.json", registry)
    write_json(artifact_root / "environment.json", {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "deepeval": importlib.metadata.version("deepeval"),
        "generation_provider": config["generation"]["provider_id"],
        "generation_model": config["generation"]["model"],
        "credential_environment_presence": {
            name: bool(os.environ.get(name)) for name in (
                "LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL",
                "DEEPEVAL_JUDGE_API_KEY", "DEEPEVAL_JUDGE_BASE_URL", "DEEPEVAL_JUDGE_MODEL",
            )
        },
    })

    if probe_only:
        generation_probe = artifact_root / "generation_probe_manifest.json"
        if not generation_probe.is_file():
            _run_generation_probes(config, generation_probe)
        judge_probe_path = artifact_root / "deepeval/judge_probe_manifest.json"
        if not judge_probe_path.is_file():
            endpoint, probe_records = select_and_probe_judge(config)
            write_json(
                judge_probe_path,
                {
                    "schema_version": "paid-judge-probe-v1",
                    "provider_id": endpoint.provider_id,
                    "model": endpoint.model,
                    "protocol": endpoint.protocol,
                    "judge_fallback_used": endpoint.fallback_used,
                    "same_provider_judge": endpoint.same_provider_judge,
                    "same_model_judge_bias": endpoint.same_model_judge_bias,
                    "completed": sum(bool(row.get("completed")) for row in probe_records),
                    "valid_score": sum(bool(row.get("valid_score")) for row in probe_records),
                    "valid_reason": sum(bool(row.get("valid_reason")) for row in probe_records),
                    "model_identity_match": all(
                        bool(row.get("model_identity_match"))
                        for row in probe_records
                        if row.get("completed")
                    ),
                    "real_paid_api": True,
                    "mock_judge": False,
                    "records": probe_records,
                },
            )
        _require_paid_probe_manifests(artifact_root)
        return artifact_root

    if not render_only:
        _require_paid_probe_manifests(artifact_root)

    predictions: dict[str, list[dict[str, Any]]] = {}
    if render_only:
        for system in PRIMARY_SYSTEMS:
            predictions[system] = read_jsonl(artifact_root / "predictions" / f"{system}.jsonl")
    elif judge_only:
        for system in PRIMARY_SYSTEMS:
            predictions[system] = read_jsonl(artifact_root / "predictions" / f"{system}.jsonl")
    else:
        selected = set(PRIMARY_SYSTEMS if method is None else [method])
        if "fireagent_full_a_cham" in selected:
            predictions["fireagent_full_a_cham"] = _run_fireagent(
                cases, config, skip_completed=skip_completed or resume,
                destination=artifact_root / "predictions/fireagent_full_a_cham.jsonl",
            )
        for baseline in BASELINES:
            if baseline not in selected:
                continue
            source_path, summary = _run_external_method(
                baseline, config, external_repo, external_run_id,
                skip_completed=skip_completed or resume, retry_failed=retry_failed,
            )
            raw_rows = read_jsonl(source_path)
            rows = [_normalize_external(row, baseline, roots) for row in raw_rows]
            predictions[baseline] = rows
            write_jsonl(artifact_root / "predictions" / f"{baseline}.jsonl", rows)
            write_json(artifact_root / "structured_results" / f"{baseline}_external_formal_summary.json", portable(summary, roots))
        if method is not None:
            return artifact_root
        for system in PRIMARY_SYSTEMS:
            if system not in predictions:
                predictions[system] = read_jsonl(artifact_root / "predictions" / f"{system}.jsonl")
    _validate_predictions(cases, predictions)
    for system, rows in predictions.items():
        if system != "direct_llm":
            write_jsonl(artifact_root / "retrieval" / f"{system}.jsonl", [
                {"case_id": row["case_id"], "system_id": system, "retrieval_context": row.get("retrieval_context"), "retrieved_document_ids": row.get("retrieved_document_ids")}
                for row in rows
            ])

    catalog = _action_catalog(external_repo)
    case_by_id = {case["case_id"]: case for case in cases}
    deterministic_rows = [
        deterministic_case_score(case_by_id[row["case_id"]], row, catalog)
        for system_rows in predictions.values() for row in system_rows
    ]
    write_jsonl(artifact_root / "deterministic_results/per_case_deterministic.jsonl", deterministic_rows)
    structured_rows = [{key: value for key, value in row.items() if key not in {"deterministic_safety_score"}} for row in deterministic_rows]
    write_jsonl(artifact_root / "structured_results/per_case_structured.jsonl", structured_rows)

    deepeval_root = artifact_root / "deepeval"
    if render_only:
        deepeval_rows = read_jsonl(deepeval_root / "per_case_scores.jsonl")
        metric_summary = json.loads((deepeval_root / "metric_summary.json").read_text(encoding="utf-8"))
        probe_records = json.loads((deepeval_root / "judge_run_manifest.json").read_text(encoding="utf-8")).get("probes", [])
        judge = None
        failures = read_jsonl(deepeval_root / "judge_failures.jsonl")
    else:
        deepeval_rows, metric_summary, judge, probe_records, failures = _run_deepeval(
            cases, predictions, config, deepeval_root, retry_failed=retry_failed,
        )
        endpoint = judge.endpoint
        judge_manifest = {
            "schema_version": "deepeval-paid-judge-run-v1",
            "deepeval_version": importlib.metadata.version("deepeval"),
            "provider_id": endpoint.provider_id,
            "model": endpoint.model,
            "protocol": endpoint.protocol,
            "repetitions": 3,
            "aggregation": "median",
            "paid_api_required": True,
            "real_judge_api": True,
            "mock_judge": False,
            "heuristic_judge": False,
            "judge_fallback_used": endpoint.fallback_used,
            "same_provider_judge": endpoint.same_provider_judge,
            "same_model_judge_bias": endpoint.same_model_judge_bias,
            "probes": probe_records,
            "completed": sum(bool(row.get("completed")) for row in probe_records),
            "valid_score": sum(bool(row.get("valid_score")) for row in probe_records),
            "valid_reason": sum(bool(row.get("valid_reason")) for row in probe_records),
            "model_identity_match": all(row.get("model_identity_match") for row in probe_records if row.get("completed")),
            "deepeval_judge_calls": len(read_jsonl(deepeval_root / "judge_call_receipts.jsonl")) + sum(bool(row.get("completed")) for row in probe_records),
        }
        write_json(deepeval_root / "judge_run_manifest.json", judge_manifest)

    per_case_scores, score_summary = compute_scores(cases, list(PRIMARY_SYSTEMS), deepeval_rows, deterministic_rows)
    write_jsonl(artifact_root / "scores/per_case_scores.jsonl", per_case_scores)
    _write_score_files(artifact_root / "scores", per_case_scores, score_summary)
    statistics_rows = paired_statistics(
        per_case_scores, reference="fireagent_full_a_cham", baselines=list(BASELINES),
        threshold=float(config["statistics"]["practical_effect_threshold"]),
    )
    write_json(artifact_root / "statistics/paired_statistics.json", statistics_rows)
    write_csv(artifact_root / "statistics/paired_statistics.csv", statistics_rows)

    controlled = _run_controlled(
        cases, predictions, config, catalog, artifact_root / "controlled_module_replacement",
        skip_completed=skip_completed or resume or render_only,
    )
    controlled_deterministic, controlled_deltas = _controlled_deltas(
        controlled, cases, score_summary, catalog, artifact_root / "controlled_module_replacement",
    )
    usage = _generation_usage(predictions, config)
    generation_probe_manifest = json.loads(
        (artifact_root / "generation_probe_manifest.json").read_text(encoding="utf-8")
    )
    generation_probe_records = list(generation_probe_manifest.get("records") or [])
    usage["generation_probe_calls"] = sum(
        bool(row.get("completed")) for row in generation_probe_records
    )
    usage["generation_probe_input_tokens"] = sum(
        int((row.get("usage") or {}).get("prompt_tokens") or (row.get("usage") or {}).get("input_tokens") or 0)
        for row in generation_probe_records
    )
    usage["generation_probe_output_tokens"] = sum(
        int((row.get("usage") or {}).get("completion_tokens") or (row.get("usage") or {}).get("output_tokens") or 0)
        for row in generation_probe_records
    )
    preflight_judge_manifest = json.loads(
        (artifact_root / "deepeval/judge_probe_manifest.json").read_text(encoding="utf-8")
    )
    preflight_judge_records = list(preflight_judge_manifest.get("records") or [])
    usage["preflight_judge_probe_calls"] = sum(
        bool(row.get("completed")) for row in preflight_judge_records
    )
    usage["preflight_judge_probe_input_tokens"] = sum(
        int(row.get("input_tokens") or 0) for row in preflight_judge_records
    )
    usage["preflight_judge_probe_output_tokens"] = sum(
        int(row.get("output_tokens") or 0) for row in preflight_judge_records
    )
    if judge is not None:
        _merge_judge_usage(
            usage,
            judge,
            probe_records,
            config,
            call_records=read_jsonl(deepeval_root / "judge_call_receipts.jsonl"),
        )
    else:
        manifest = json.loads((deepeval_root / "judge_run_manifest.json").read_text(encoding="utf-8"))
        usage["generation_calls"] = sum(row["generation_calls"] for row in usage["systems"].values())
        usage["judge_calls"] = int(manifest.get("deepeval_judge_calls") or 0)
        usage["embedding_calls"] = sum(row["embedding_calls"] for row in usage["systems"].values())
    write_json(artifact_root / "api_usage.json", usage)
    chart_manifest = generate_charts(
        artifact_root / "charts", metric_summary=metric_summary,
        per_case_scores=per_case_scores, paired_rows=statistics_rows,
        controlled_rows=controlled_deltas, api_usage=usage,
    )
    write_csv(artifact_root / "tables/deepeval_metric_summary.csv", [
        {"system_id": system, "metric_id": metric, **values}
        for system, block in metric_summary["systems"].items()
        for metric, values in block["metrics"].items()
    ])
    write_csv(artifact_root / "tables/system_scores.csv", [
        {"system_id": system, **values} for system, values in score_summary["systems"].items()
    ])
    limitations = [
        "The public 12-case split is legacy-converted and its labels have medium confidence with no completed adjudication.",
        "The main FireAgent resource bundle contains candidate/unreviewed assets; semantic and safety results therefore require publication qualification.",
        "The external corpus is small (two evidence chunks plus a compact KG), limiting retrieval generalizability.",
        "Provider pricing is unavailable; reported cost uses a frozen conservative notional rate and is not an invoice.",
        "Controlled-track semantic output/RAG scores reuse the exact same-run candidate proposal and retrieval scores; downstream structured and safety scores are re-executed through unchanged gates.",
    ]
    _reports(
        artifact_root, run_id=run_id, metric_summary=metric_summary,
        score_summary=score_summary, statistics_rows=statistics_rows,
        controlled=controlled_deltas, usage=usage, limitations=limitations,
        chart_manifest=chart_manifest,
    )
    (artifact_root / "README.md").write_text(
        "# DeepEval System Comparison Formal Release\n\nThis Git-trackable package contains the complete evidence chain for run `" + run_id + "`. Start with `reports/comparison_report.md`, `run_manifest.json`, `api_usage.json`, and `checksums.json`. No credential values or absolute local paths are included.\n",
        encoding="utf-8",
    )
    metric_completion = _metric_completion_gate(deepeval_rows, list(PRIMARY_SYSTEMS), cases)
    write_json(artifact_root / "deepeval/metric_completion_gate.json", metric_completion)
    required_metric_complete = bool(metric_completion["pass"])
    external_summaries = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (artifact_root / "structured_results").glob("*_external_formal_summary.json")
    ]
    external_formal = all((row.get("formal_compliance") or {}).get("formal_result") is True for row in external_summaries) and len(external_summaries) == 5
    manifest = {
        "schema_version": "deepeval-system-comparison-real-run-v1",
        "run_id": run_id,
        "completed_at": now(),
        "formal_result": bool(required_metric_complete and external_formal and usage.get("generation_calls", 0) > 0 and usage.get("judge_calls", 0) > 0),
        "transactional_publish_success": external_formal,
        "complete_freeze": True,
        "real_generation_api": usage.get("generation_calls", 0) > 0,
        "mock_generation": False,
        "offline_generation": False,
        "real_judge_api": usage.get("judge_calls", 0) > 0,
        "mock_judge": False,
        "heuristic_judge": False,
        "generation_calls": usage.get("generation_calls"),
        "deepeval_judge_calls": usage.get("judge_calls"),
        "embedding_calls": usage.get("embedding_calls"),
        "primary_systems": list(PRIMARY_SYSTEMS),
        "controlled_systems": list(CONTROLLED_MAP),
        "case_count": len(cases),
        "publication_status": "SUPPORTED_WITH_QUALIFICATION",
        "qualification": limitations[1],
    }
    write_json(artifact_root / "run_manifest.json", manifest)
    audit = _final_audit(artifact_root, REPO_ROOT)
    if any((audit["ignored_files"], audit["oversized_files"], audit["secret_scan_findings"], audit["absolute_path_findings"])) or not audit["git_add_dry_run_success"]:
        raise RuntimeError("artifact Git/security audit failed")
    return artifact_root


def cli_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run paid FireAgent + External Baseline DeepEval comparison")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--confirm-paid-api", action="store_true")
    parser.add_argument("--method", choices=PRIMARY_SYSTEMS)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--skip-completed", action="store_true")
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--rebuild-indexes", action="store_true")
    parser.add_argument("--judge-only", action="store_true")
    parser.add_argument("--render-only", action="store_true")
    parser.add_argument("--probe-only", action="store_true")
    parser.add_argument("--resume-from-run-id")
    parser.add_argument(
        "--bm25-repair-source",
        type=Path,
        help="Validated external BM25-only formal prediction checkpoint used with --resume-from-run-id.",
    )
    args = parser.parse_args(argv)
    if args.bm25_repair_source is not None and args.resume_from_run_id is None:
        parser.error("--bm25-repair-source requires --resume-from-run-id")
    root = run_real_comparison(
        config_path=args.config.resolve(), run_id=args.run_id,
        confirm_paid_api=args.confirm_paid_api, method=args.method,
        resume=args.resume, skip_completed=args.skip_completed,
        retry_failed=args.retry_failed, rebuild_indexes=args.rebuild_indexes,
        judge_only=args.judge_only, render_only=args.render_only,
        probe_only=args.probe_only, resume_from_run_id=args.resume_from_run_id,
        bm25_repair_source=(args.bm25_repair_source.resolve() if args.bm25_repair_source else None),
    )
    print(json.dumps({"run_id": args.run_id, "artifact_root": root.relative_to(REPO_ROOT).as_posix()}, ensure_ascii=False))
    return 0


__all__ = ["PRIMARY_SYSTEMS", "cli_main", "run_real_comparison"]
