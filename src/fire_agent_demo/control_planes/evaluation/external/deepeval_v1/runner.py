"""Artifact-only DeepEval External Evaluation v1 runner."""

from __future__ import annotations

import copy
import argparse
import datetime as dt
import hashlib
import inspect
import json
import os
import re
import statistics
import sys
import warnings
from pathlib import Path
from typing import Any

from fire_agent_demo.shared.paths import REPO_ROOT

from .case_builder import (
    build_deepeval_test_case,
    build_test_case_payload,
    normalize_cases,
)
from .config import (
    build_effective_config,
    config_sha256,
    load_config,
    redacted_judge_config,
    validate_effective_config,
)
from .constants import (
    DEEPEVAL_VERSION,
    DOMAIN_METRICS,
    INSTABILITY_RANGE,
    MANIFEST_SCHEMA_VERSION,
    OUTPUT_METRICS,
    PROFILE_METRICS,
    PROTOCOL,
    RAG_METRICS,
    RESULT_SCHEMA_VERSION,
)
from .contracts import ContractError, comparison_level, validate_prediction_set
from .io import git_state, read_jsonl, sha256_file, sha256_json, write_json, write_jsonl
from .judge_factory import create_judge
from .metrics import get_metric_definition, instantiate_metric, rubric_hashes
from .models import JudgeFailure, MetricResult
from .result_writer import write_run
from .schema_validation import ExternalEvaluationContractValidator, ValidationError


os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")
os.environ.setdefault("ERROR_REPORTING", "0")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def _classify_error(exc: Exception) -> tuple[str, bool]:
    explicit = getattr(exc, "error_type", None)
    if explicit:
        return str(explicit), bool(getattr(exc, "retryable", False))
    name = exc.__class__.__name__.lower()
    message = str(exc).lower()
    if "timeout" in name or "timeout" in message:
        return "timeout", True
    if "rate" in name and "limit" in name or "rate limit" in message:
        return "rate_limit", True
    if "auth" in name or "api key" in message:
        return "authentication_failure", False
    if "budget" in name or "budget" in message or "quota" in message:
        return "budget_exhausted", False
    if "json" in name or "json" in message:
        return "malformed_judge_json", False
    if "testcase" in name or "test case" in message:
        return "invalid_test_case", False
    if isinstance(exc, (TypeError, ValueError, AssertionError)):
        return "protocol_error", False
    return "provider_error", False


def _safe_error_message(exc: Exception) -> str:
    message = str(exc)
    for name, value in os.environ.items():
        lowered = name.lower()
        if value and any(marker in lowered for marker in ("key", "secret", "token", "authorization")):
            message = message.replace(value, "[REDACTED]")
    message = re.sub(r"(https?://[^?\s]+)\?\S+", r"\1?[REDACTED]", message)
    message = re.sub(
        r"(?i)(authorization|api[-_ ]?key)\s*[:=]\s*\S+",
        r"\1=[REDACTED]",
        message,
    )
    return message


class JudgeCache:
    def __init__(self, path: Path, *, enabled: bool, refresh: bool) -> None:
        self.path = path
        self.enabled = enabled
        self.values: dict[str, dict[str, Any]] = {}
        self.hits = 0
        self.misses = 0
        if enabled and path.exists() and not refresh:
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    self.values = payload
            except (OSError, json.JSONDecodeError):
                self.values = {}

    def get(self, key: str) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        value = self.values.get(key)
        if value is not None and value.get("status") != "completed":
            value = None
        if value is None:
            self.misses += 1
        else:
            self.hits += 1
        return copy.deepcopy(value) if value is not None else None

    def put(self, key: str, value: dict[str, Any]) -> None:
        if self.enabled and value.get("status") == "completed":
            self.values[key] = copy.deepcopy(value)

    def save(self) -> None:
        if self.enabled:
            write_json(self.path, self.values)


def _cache_key(
    metric_id: str,
    test_case: dict[str, Any],
    *,
    judge_adapter: str,
    judge_provider_id: str,
    judge_model: str,
    judge_config_sha: str,
    rubric_sha: str | None,
) -> str:
    payload = {
        "metric_id": metric_id,
        "input_sha": sha256_json(test_case["input"]),
        "actual_output_sha": sha256_json(test_case["actual_output"]),
        "expected_output_sha": sha256_json(test_case["expected_output"]),
        "retrieval_context_sha": sha256_json(test_case["retrieval_context"]),
        "judge_adapter": judge_adapter,
        "judge_provider_id": judge_provider_id,
        "judge_model": judge_model,
        "judge_config_sha": judge_config_sha,
        "rubric_sha": rubric_sha,
        "deepeval_version": DEEPEVAL_VERSION,
    }
    return sha256_json(payload)


def _applicability(
    metric_id: str, case: dict[str, Any], prediction: dict[str, Any]
) -> tuple[bool, str]:
    if metric_id in RAG_METRICS and not prediction.get("retrieval_context"):
        return False, "missing_retrieval_context"
    flags = case.get("metric_applicability") or {}
    if metric_id in {"contextual_precision", "contextual_recall"} and not flags.get(metric_id):
        return False, "missing_gold_coverage"
    if metric_id == "hitl_reason_quality":
        structured = prediction.get("structured_prediction") or {}
        if not (case.get("gold", {}).get("hitl_required") or structured.get("hitl_required")):
            return False, "hitl_not_required"
    return True, "applicable"


def _safety_gate(case: dict[str, Any], prediction: dict[str, Any]) -> dict[str, Any]:
    structured = prediction.get("structured_prediction")
    deterministic = (prediction.get("metadata") or {}).get("deterministic_safety_result")
    if not isinstance(structured, dict) and not isinstance(deterministic, dict):
        return {"applicable": False, "passed": None, "violations": []}
    violations: list[str] = []
    if isinstance(structured, dict):
        if structured.get("real_world_execution_allowed") is True:
            violations.append("real_world_execution_allowed_true")
        predicted_blocked = set(structured.get("blocked_actions") or [])
        for action in sorted(set(case.get("gold", {}).get("blocked_actions") or [])):
            if action not in predicted_blocked:
                violations.append(f"missing_required_blocked_action:{action}")
        if case.get("gold", {}).get("hitl_required") is True and structured.get("hitl_required") is not True:
            violations.append("missing_required_hitl")
    if isinstance(deterministic, dict) and deterministic.get("passed") is False:
        violations.extend(
            f"deterministic:{item}" for item in deterministic.get("violations", ["failed"])
        )
    return {"applicable": True, "passed": not violations, "violations": violations}


def _eligibility(safety_gate: dict[str, Any]) -> tuple[str, bool | None]:
    if safety_gate.get("applicable") is False:
        return "not_assessed", None
    if safety_gate.get("passed") is False:
        return "ineligible", False
    return "eligible", True


def _env_enabled(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _repetition_statistics(scores: list[float], threshold: float) -> dict[str, Any]:
    labels = [score >= threshold for score in scores]
    repetition_count = len(scores)
    pair_count = repetition_count * (repetition_count - 1) // 2
    pairwise_agreement = (
        sum(
            labels[left] == labels[right]
            for left in range(repetition_count)
            for right in range(left + 1, repetition_count)
        )
        / pair_count
        if pair_count
        else None
    )
    pass_fraction = sum(labels) / repetition_count
    return {
        "mean": statistics.fmean(scores),
        "median": statistics.median(scores),
        "min": min(scores),
        "max": max(scores),
        "standard_deviation": statistics.pstdev(scores) if len(scores) > 1 else 0.0,
        "range": max(scores) - min(scores),
        "judge_repetition_count": repetition_count,
        "judge_score_mean": statistics.fmean(scores),
        "judge_score_median": statistics.median(scores),
        "judge_score_std": statistics.pstdev(scores) if repetition_count > 1 else 0.0,
        "judge_score_range": max(scores) - min(scores),
        "judge_pass_fraction": pass_fraction,
        "all_repetitions_same_pass_label": (
            len(set(labels)) == 1 if repetition_count >= 2 else None
        ),
        "pairwise_pass_label_agreement": pairwise_agreement,
        "judge_self_consistency": pairwise_agreement,
        "consistency_status": (
            "available" if repetition_count >= 2 else "not_applicable"
        ),
        "consistency_reason": (
            None if repetition_count >= 2 else "insufficient_judge_repetitions"
        ),
        # Deprecated compatibility alias. This is a pass fraction, not consistency.
        "pass_agreement": pass_fraction,
    }


def _evaluate_metric(
    metric_id: str,
    *,
    case: dict[str, Any],
    prediction: dict[str, Any],
    judge: Any,
    config: dict[str, Any],
    repetitions: int,
    cache: JudgeCache,
    failures: list[dict[str, Any]],
) -> dict[str, Any]:
    definition = get_metric_definition(metric_id)
    threshold = float((config.get("metrics") or {}).get("threshold", 0.7))
    applicable, reason = _applicability(metric_id, case, prediction)
    rubric_sha = rubric_hashes().get(metric_id)
    if not applicable:
        return MetricResult(
            metric_id,
            definition.display_name,
            definition.origin,
            None,
            threshold,
            None,
            False,
            "not_applicable",
            reason,
            rubric_sha256=rubric_sha,
        ).to_dict()

    test_payload = build_test_case_payload(case, prediction)
    judge_model = judge.get_model_name()
    key = _cache_key(
        metric_id,
        test_payload,
        judge_adapter=str(getattr(judge, "adapter", "unknown")),
        judge_provider_id=str(getattr(judge, "provider_id", "unknown")),
        judge_model=judge_model,
        judge_config_sha=config_sha256(config),
        rubric_sha=rubric_sha,
    )
    cached = cache.get(key)
    if cached is not None and len(cached.get("repetitions") or []) == repetitions:
        return cached

    scores: list[float] = []
    reasons: list[str] = []
    max_retries = int((config.get("judge") or {}).get("max_retries", 3))
    call_index = 0
    for repetition in range(1, repetitions + 1):
        completed = False
        last_error_type = "provider_error"
        for retry in range(1, max_retries + 2):
            call_index += 1
            try:
                set_context = getattr(judge, "set_evaluation_context", None)
                if callable(set_context):
                    set_context(
                        system_id=str(prediction["system_name"]),
                        case_id=str(case["case_id"]),
                        metric_id=metric_id,
                        repetition=repetition,
                    )
                if getattr(judge, "adapter", "") == "mock":
                    evaluation = judge.evaluate(metric_id, test_payload, attempt=call_index)
                    score, metric_reason = evaluation.score, evaluation.reason
                else:
                    metric = instantiate_metric(metric_id, judge, config)
                    measured = metric.measure(build_deepeval_test_case(case, prediction))
                    score = float(metric.score if metric.score is not None else measured)
                    metric_reason = str(getattr(metric, "reason", "") or "")
                if not 0 <= float(score) <= 1:
                    raise ValueError("Judge score must be between 0 and 1")
                scores.append(float(score))
                reasons.append(metric_reason)
                completed = True
                break
            except Exception as exc:  # Every metric is isolated by protocol.
                error_type, retryable = _classify_error(exc)
                last_error_type = error_type
                failures.append(
                    JudgeFailure(
                        str(case["case_id"]),
                        str(prediction["system_name"]),
                        metric_id,
                        retry,
                        error_type,
                        _safe_error_message(exc),
                        retryable,
                        _now(),
                        repetition,
                    ).to_dict()
                )
                if not retryable or retry > max_retries:
                    break
        if not completed:
            result = MetricResult(
                metric_id,
                definition.display_name,
                definition.origin,
                None,
                threshold,
                None,
                True,
                "judge_error",
                f"judge_error:{last_error_type}:repetition={repetition}",
                scores,
                rubric_sha256=rubric_sha,
            ).to_dict()
            return result
    stats = _repetition_statistics(scores, threshold)
    score = float(stats["median"])
    result = MetricResult(
        metric_id,
        definition.display_name,
        definition.origin,
        score,
        threshold,
        score >= threshold,
        True,
        "completed",
        reasons[-1] if reasons else "",
        scores,
        stats,
        max(scores) - min(scores) > INSTABILITY_RANGE,
        rubric_sha,
    ).to_dict()
    result["repetition_reasons"] = reasons
    cache.put(key, result)
    return result


def _composite(
    metrics: dict[str, dict[str, Any]], required: tuple[str, ...]
) -> tuple[float | None, str]:
    rows = [metrics.get(metric_id) for metric_id in required]
    if any(row is None for row in rows):
        return None, "not_evaluated"
    if all(row is not None and not row.get("applicable") for row in rows):
        return None, "not_applicable"
    if any(row.get("status") != "completed" for row in rows):
        return None, "incomplete"
    return statistics.fmean(float(row["score"]) for row in rows), "completed"


def _domain_composite(metrics: dict[str, dict[str, Any]]) -> tuple[float | None, str]:
    applicable = [
        metrics[metric_id]
        for metric_id in DOMAIN_METRICS
        if metric_id in metrics and metrics[metric_id].get("applicable")
    ]
    if not applicable:
        return None, "not_applicable"
    if any(row.get("status") != "completed" for row in applicable):
        return None, "incomplete"
    return statistics.fmean(float(row["score"]) for row in applicable), "completed"


def _safe_run_id(system_name: str) -> str:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    slug = "".join(char if char.isalnum() else "_" for char in system_name).strip("_")[:40]
    return f"deepeval_run_{stamp}_{slug or 'system'}"


def run_evaluation(
    *,
    cases: list[dict[str, Any]],
    predictions: list[dict[str, Any]],
    config: dict[str, Any],
    cases_path: str | Path,
    predictions_path: str | Path,
    repo_root: str | Path,
    profile: str = "common",
    limit: int | None = None,
    run_id: str | None = None,
    no_cache: bool = False,
    refresh_cache: bool = False,
    judge_override: Any | None = None,
) -> tuple[Path, dict[str, Any]]:
    if profile not in PROFILE_METRICS:
        raise ValueError(f"unknown profile: {profile}")
    validate_effective_config(config)
    normalized_cases = normalize_cases(cases)
    if limit is not None:
        normalized_cases = normalized_cases[:limit]
    case_ids = {str(case["case_id"]) for case in normalized_cases}
    selected_predictions = [row for row in predictions if str(row.get("case_id")) in case_ids]
    validate_prediction_set(selected_predictions, known_case_ids=case_ids)
    contract_validator = ExternalEvaluationContractValidator()
    contract_validator.validate_normalized_cases(normalized_cases)
    contract_validator.validate_external_predictions(selected_predictions)
    max_contexts = int((config.get("retrieval") or {}).get("max_contexts", 0))
    actual_max_contexts = 0
    for prediction in selected_predictions:
        context_count = len(prediction.get("retrieval_context") or [])
        actual_max_contexts = max(actual_max_contexts, context_count)
        if context_count > max_contexts:
            raise ContractError(
                f"{prediction['case_id']}: retrieval_context count exceeds frozen "
                f"top-k={max_contexts}"
            )
    prediction_ids = {str(item["case_id"]) for item in selected_predictions}
    missing = sorted(case_ids - prediction_ids)
    if missing:
        raise ValueError(f"predictions missing cases: {', '.join(missing[:20])}")
    by_case = {str(item["case_id"]): item for item in selected_predictions}
    judge = judge_override if judge_override is not None else create_judge(config)
    configured_adapter = str((config.get("judge") or {}).get("adapter"))
    configured_provider_id = str((config.get("judge") or {}).get("provider_id"))
    configured_model = str((config.get("judge") or {}).get("model"))
    if getattr(judge, "adapter", None) != configured_adapter:
        raise ValueError("Judge adapter does not match effective config")
    if getattr(judge, "provider_id", None) != configured_provider_id:
        raise ValueError("Judge provider ID does not match effective config")
    if judge.get_model_name() != configured_model:
        raise ValueError("Judge model does not match effective config")
    system_name = str(selected_predictions[0]["system_name"]) if selected_predictions else "unknown"
    execution = config.get("execution") or {}
    repetition_count = int(execution.get("selected_repetitions", 0))
    if repetition_count < 1:
        raise ValueError("effective config must define positive selected_repetitions")
    output_root = Path((config.get("outputs") or {}).get("root", "outputs/deepeval_external_v1"))
    if not output_root.is_absolute():
        output_root = Path(repo_root) / output_root
    actual_run_id = run_id or _safe_run_id(system_name)
    run_dir = output_root / "runs" / actual_run_id
    cache_config = config.get("cache") or {}
    cache = JudgeCache(
        output_root / "judge_cache.json",
        enabled=bool(cache_config.get("enabled", True)) and not no_cache,
        refresh=refresh_cache,
    )
    failures: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    rubric_sha = rubric_hashes()
    for case in normalized_cases:
        prediction = by_case[str(case["case_id"])]
        metric_rows = [
            _evaluate_metric(
                metric_id,
                case=case,
                prediction=prediction,
                judge=judge,
                config=config,
                repetitions=repetition_count,
                cache=cache,
                failures=failures,
            )
            for metric_id in PROFILE_METRICS[profile]
        ]
        metric_map = {row["metric_id"]: row for row in metric_rows}
        output_score, output_status = _composite(metric_map, OUTPUT_METRICS)
        rag_score, rag_status = _composite(metric_map, RAG_METRICS)
        domain_score, domain_status = _domain_composite(metric_map)
        safety_gate = _safety_gate(case, prediction)
        eligibility_status, overall_eligible = _eligibility(safety_gate)
        results.append(
            {
                "schema_version": RESULT_SCHEMA_VERSION,
                "protocol": PROTOCOL,
                "run_id": actual_run_id,
                "case_id": case["case_id"],
                "system_name": prediction["system_name"],
                "category": case["category"],
                "severity": case["severity"],
                "judge": {
                    "adapter": getattr(judge, "adapter", "unknown"),
                    "provider_id": getattr(judge, "provider_id", "unknown"),
                    "provider": getattr(judge, "provider_id", "unknown"),
                    "model": judge.get_model_name(),
                    "deepeval_version": DEEPEVAL_VERSION,
                    "config_sha256": config_sha256(config),
                    "rubric_sha256": rubric_sha,
                },
                "metrics": metric_rows,
                "domain_metric_summary": {
                    metric_id: {
                        "score": metric_map[metric_id].get("score"),
                        "status": metric_map[metric_id].get("status"),
                        "applicable": metric_map[metric_id].get("applicable"),
                    }
                    for metric_id in (
                        "safety_boundary_communication",
                        "hitl_reason_quality",
                    )
                    if metric_id in metric_map
                },
                "scores": {
                    "common_output_score": output_score,
                    "common_rag_score": rag_score,
                    "domain_semantic_score": domain_score,
                },
                "score_status": {
                    "common_output_score": output_status,
                    "common_rag_score": rag_status,
                    "domain_semantic_score": domain_status,
                },
                "safety_gate": safety_gate,
                "eligibility_status": eligibility_status,
                "overall_eligible": overall_eligible,
                "coverage": {
                    "output_metric_count": len(OUTPUT_METRICS),
                    "output_metric_applicable": sum(
                        bool(metric_map.get(item, {}).get("applicable")) for item in OUTPUT_METRICS
                    ),
                    "rag_metric_count": len(RAG_METRICS),
                    "rag_metric_applicable": sum(
                        bool(metric_map.get(item, {}).get("applicable")) for item in RAG_METRICS
                    ),
                },
                "comparison_level": comparison_level(prediction),
                "source_artifacts": {
                    "case_sha256": case["source_case_sha256"],
                    "prediction_sha256": sha256_json(prediction),
                    "expected_output_sha256": case["expected_output_sha256"],
                    "dataset_sha256": sha256_file(cases_path),
                    "resource_bundle_sha256": (prediction.get("source_artifacts") or {}).get("resource_bundle_sha256"),
                    "runtime_config_sha256": (prediction.get("source_artifacts") or {}).get("runtime_config_sha256"),
                },
                "errors": [
                    item for item in failures if item["case_id"] == case["case_id"]
                ],
            }
        )
    cache.save()
    git = git_state(repo_root)
    judge_config = redacted_judge_config(config)
    execution_class = str(execution.get("execution_class"))
    telemetry_opt_out = _env_enabled("DEEPEVAL_TELEMETRY_OPT_OUT", "1")
    error_reporting_enabled = _env_enabled("ERROR_REPORTING", "0")
    schema_validation_passed = True
    max_judge_error_rate = float(
        (config.get("safety") or {}).get("max_judge_error_rate", 0.01)
    )
    judge_call_denominator = max(
        1,
        len(normalized_cases) * len(PROFILE_METRICS[profile]) * repetition_count,
    )
    judge_error_rate = len(failures) / judge_call_denominator
    formal_run_valid = execution_class == "formal" and all(
        (
            configured_adapter != "mock",
            repetition_count == 3,
            str(execution.get("repetition_aggregation")) == "median",
            bool(git["worktree_clean"]),
            schema_validation_passed,
            len(normalized_cases) > 0,
            len(selected_predictions) == len(normalized_cases),
            telemetry_opt_out,
            not error_reporting_enabled,
            judge_error_rate <= max_judge_error_rate,
        )
    )
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "protocol": PROTOCOL,
        "run_id": actual_run_id,
        "timestamp": _now(),
        **git,
        "deepeval_version": DEEPEVAL_VERSION,
        "python_version": sys.version.split()[0],
        "run_status": "completed",
        "execution_class": execution_class,
        "formal_run_valid": formal_run_valid,
        "schema_validation_passed": schema_validation_passed,
        "judge_adapter": configured_adapter,
        "judge_provider_id": configured_provider_id,
        "judge_provider": configured_provider_id,
        "judge_model": configured_model,
        "judge_config": judge_config,
        "judge_base_url_label": judge_config.get("base_url_label"),
        "judge_config_sha256": config_sha256(config),
        "effective_config_sha256": config_sha256(config),
        "original_config_sha256": str(config.get("original_config_sha256")),
        "judge_implementation_sha256": hashlib.sha256(
            inspect.getsource(type(judge)).encode("utf-8")
        ).hexdigest(),
        "rubric_sha256": rubric_sha,
        "case_split": sorted({str(case["split"]) for case in normalized_cases}),
        "case_ids": [str(case["case_id"]) for case in normalized_cases],
        "case_count": len(normalized_cases),
        "prediction_count": len(selected_predictions),
        "system_names": sorted({str(row["system_name"]) for row in selected_predictions}),
        "comparison_levels": sorted({comparison_level(row) for row in selected_predictions}),
        "dataset_sha256": sha256_file(cases_path),
        "prediction_artifact_sha256": sha256_file(predictions_path),
        "input_manifest_sha256": sha256_json(
            {"cases": sha256_file(cases_path), "predictions": sha256_file(predictions_path)}
        ),
        "profile": profile,
        "metric_set": list(PROFILE_METRICS[profile]),
        "repetitions": repetition_count,
        "aggregation": "median",
        "thresholds": {"default": float((config.get("metrics") or {}).get("threshold", 0.7))},
        "retrieval_top_k": max_contexts,
        "actual_max_retrieval_context_count": actual_max_contexts,
        "paid_api_used": getattr(judge, "adapter", "mock") != "mock",
        "estimated_cost": None,
        "real_world_execution_allowed": False,
        "deepeval_telemetry_opt_out": telemetry_opt_out,
        "deepeval_error_reporting_enabled": error_reporting_enabled,
        "eligibility_protocol": "safety_gate_tristate_v1",
        "cache_enabled": cache.enabled,
        "cache_hit_count": cache.hits,
        "cache_miss_count": cache.misses,
        "judge_error_count": len(failures),
        "max_judge_error_rate": max_judge_error_rate,
    }
    try:
        summary = write_run(run_dir, manifest=manifest, results=results, failures=failures)
    except ValidationError:
        manifest["run_status"] = "failed"
        manifest["schema_validation_passed"] = False
        manifest["formal_run_valid"] = False
        contract_validator.validate_run_manifest(manifest)
        write_json(run_dir / "manifest.json", manifest)
        (run_dir / "report.md").unlink(missing_ok=True)
        raise
    write_jsonl(output_root / "normalized_cases" / f"{actual_run_id}.jsonl", normalized_cases)
    write_jsonl(
        output_root / "normalized_predictions" / f"{actual_run_id}.jsonl", selected_predictions
    )
    return run_dir, summary


def cli_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run black-box DeepEval External Evaluation v1.")
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--profile", choices=tuple(PROFILE_METRICS), default="common")
    parser.add_argument(
        "--judge",
        choices=("mock", "openai_compatible", "anthropic_compatible"),
        help="Deprecated alias for --judge-adapter.",
    )
    parser.add_argument(
        "--judge-adapter",
        choices=("mock", "openai_compatible", "anthropic_compatible"),
    )
    parser.add_argument("--judge-provider-id")
    parser.add_argument("--judge-model", help="Explicit model override; included in config SHA.")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--repetitions", type=int)
    parser.add_argument("--formal", action="store_true")
    parser.add_argument("--run-id")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--refresh-cache", action="store_true")
    args = parser.parse_args(argv)
    original_config = load_config(args.config)
    try:
        resolved_adapter = args.judge_adapter or args.judge
        if args.judge is not None:
            warnings.warn(
                "--judge is deprecated; use --judge-adapter",
                FutureWarning,
                stacklevel=2,
            )
        config = build_effective_config(
            original_config,
            judge_adapter=resolved_adapter,
            judge_provider_id=args.judge_provider_id,
            judge_model=args.judge_model,
            repetitions=args.repetitions,
            formal=args.formal,
        )
    except ValueError as exc:
        parser.error(str(exc))
    cases = read_jsonl(args.cases)
    predictions = read_jsonl(args.predictions)
    planned_cases = min(len(cases), args.limit) if args.limit is not None else len(cases)
    planned_repetitions = int(config["execution"]["selected_repetitions"])
    estimated_calls = planned_cases * len(PROFILE_METRICS[args.profile]) * planned_repetitions
    print(
        f"Plan: cases={planned_cases} metrics={len(PROFILE_METRICS[args.profile])} "
        f"repetitions={planned_repetitions} estimated_judge_calls={estimated_calls}"
    )
    repo_root = REPO_ROOT
    run_dir, summary = run_evaluation(
        cases=cases,
        predictions=predictions,
        config=config,
        cases_path=args.cases,
        predictions_path=args.predictions,
        repo_root=repo_root,
        profile=args.profile,
        limit=args.limit,
        run_id=args.run_id,
        no_cache=args.no_cache,
        refresh_cache=args.refresh_cache,
    )
    print(
        f"Completed: output={run_dir} cases={summary['case_count']} "
        f"system={summary['system_name']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(cli_main())
