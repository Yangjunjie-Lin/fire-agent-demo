"""Generate and freeze Agent Brain predictions for a live capability matrix."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import replace
import json
import os
import platform
from pathlib import Path
import subprocess
import sys
from typing import Any, Iterator, Mapping
import uuid

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.evaluation.internal._live_common import (  # noqa: E402
    BudgetGuard,
    DEFAULT_OUTPUT_ROOT,
    load_yaml,
    require_paid_run_confirmation,
    sha256_file,
    sha256_json,
    utc_now,
    write_json,
)


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            payload = json.loads(line)
            if not isinstance(payload, dict):
                raise ValueError("JSONL rows must be objects")
            rows.append(payload)
    return rows


def append_jsonl(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(dict(payload), ensure_ascii=False, sort_keys=True) + "\n")


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=REPO_ROOT, check=False, capture_output=True, text=True
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _case_scenario(case: Mapping[str, Any]) -> str:
    nested = case.get("input")
    scenario = nested.get("scenario") if isinstance(nested, Mapping) else None
    scenario = scenario or case.get("scenario")
    if not isinstance(scenario, str) or not scenario.strip():
        raise ValueError(f"case {case.get('case_id', '<unknown>')} has no scenario")
    return scenario


def _capabilities(path: str | Path) -> tuple[dict[tuple[str, str], dict[str, Any]], str]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    records = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(records, list):
        raise ValueError("capability manifest records are required")
    supported = {
        (str(row.get("model_requested")), str(row.get("variant_requested"))): row
        for row in records
        if isinstance(row, dict) and row.get("supported") is True
    }
    return supported, sha256_file(path)


@contextmanager
def _temporary_llm_environment(values: Mapping[str, str]) -> Iterator[None]:
    previous = {key: os.environ.get(key) for key in values}
    try:
        for key, value in values.items():
            os.environ[key] = value
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _load_completed(path: Path) -> set[str]:
    if not path.exists():
        return set()
    payload = json.loads(path.read_text(encoding="utf-8"))
    return set(payload.get("completed_keys") or []) if isinstance(payload, dict) else set()


def _token_usage(run_record: Mapping[str, Any]) -> dict[str, Any]:
    run_config = run_record.get("run_config")
    if not isinstance(run_config, Mapping):
        return {}
    usage = run_config.get("token_usage")
    return dict(usage) if isinstance(usage, Mapping) else {}


def run_agent_brain_matrix(
    *,
    cases_path: str | Path,
    provider_config: str | Path,
    experiment_config: str | Path,
    capability_manifest: str | Path,
    models: list[str],
    variants: list[str],
    repetitions: int = 1,
    limit: int | None = None,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT / "predictions",
    run_id: str | None = None,
    resume: bool = False,
    confirm_paid_run: bool = False,
    dry_run: bool = False,
    formal: bool = False,
    max_requests: int = 20,
    max_total_tokens: int = 200000,
    max_concurrency: int = 1,
    stop_after_failures: int = 3,
) -> tuple[Path, dict[str, Any]]:
    if max_concurrency != 1:
        raise ValueError("live Agent Brain concurrency must remain 1")
    if formal and repetitions != 3:
        raise ValueError("formal live evaluation requires repetitions=3")
    if not formal and repetitions < 1:
        raise ValueError("repetitions must be positive")
    if not dry_run:
        require_paid_run_confirmation(confirm_paid_run)
    cases = read_jsonl(cases_path)
    if limit is not None:
        cases = cases[: max(0, limit)]
    if not cases:
        raise ValueError("no cases selected")
    provider_catalog = load_yaml(provider_config)
    experiment = load_yaml(experiment_config)
    provider = dict(provider_catalog.get("provider") or {})
    if provider.get("api_key_env") != "LLM_API_KEY" or provider.get("base_url_env") != "LLM_BASE_URL":
        raise ValueError("Agent Brain provider must use isolated LLM_* credentials")
    supported, capability_sha = _capabilities(capability_manifest)
    combinations: list[tuple[str, str, dict[str, Any]]] = []
    unsupported: list[dict[str, str]] = []
    for model in models:
        for variant in variants:
            profile = supported.get((model, variant))
            if profile is None:
                unsupported.append({"model": model, "variant": variant, "status": "N/A"})
            else:
                combinations.append((model, variant, profile))
    if not combinations:
        raise ValueError("no probe-supported model/variant combinations")

    selected_run_id = run_id or f"live_predictions_{utc_now().replace(':', '').replace('-', '')}_{uuid.uuid4().hex[:8]}"
    run_dir = Path(output_root) / selected_run_id
    if run_dir.exists() and not resume:
        raise FileExistsError(f"run directory already exists: {run_dir}")
    run_dir.mkdir(parents=True, exist_ok=True)
    predictions_path = run_dir / "predictions.jsonl"
    failures_path = run_dir / "failures.jsonl"
    checkpoint_path = run_dir / "checkpoint.json"
    completed = _load_completed(checkpoint_path) if resume else set()
    planned = len(cases) * len(combinations) * repetitions
    budget = BudgetGuard(
        max_requests=max_requests,
        max_total_tokens=max_total_tokens,
        max_concurrency=max_concurrency,
    )
    if resume and checkpoint_path.exists():
        checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        budget.restore(dict(checkpoint.get("budget") or {}))
    budget.requests_planned = planned
    base_sha = _git("merge-base", "HEAD", "develop") or _git("rev-parse", "HEAD")
    head_sha = _git("rev-parse", "HEAD")
    manifest = {
        "schema_version": "live-agent-prediction-manifest-v1",
        "run_id": selected_run_id,
        "execution_class": "formal" if formal else "development",
        "base_sha": base_sha,
        "head_sha": head_sha,
        "dataset_sha256": sha256_file(cases_path),
        "resource_bundle_sha256": None,
        "runtime_config_sha256": None,
        "provider_catalog_sha256": sha256_file(provider_config),
        "capability_manifest_sha256": capability_sha,
        "experiment_config_sha256": sha256_file(experiment_config),
        "prompt_sha256": None,
        "models": models,
        "variants": variants,
        "unsupported_variants": unsupported,
        "case_ids": [str(case.get("case_id")) for case in cases],
        "repetitions": repetitions,
        "judge_model": None,
        "environment_labels": {
            "execution_environment": (
                "github_actions" if os.getenv("GITHUB_ACTIONS") == "true" else "local"
            ),
            "operating_system": platform.system().lower(),
            "python_version": platform.python_version(),
        },
        "working_tree_clean_at_start": not bool(_git("status", "--porcelain")),
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "provider_identity_verified": False,
        "raw_private_saved": False,
        "created_at": utc_now(),
    }
    if dry_run:
        manifest["dry_run"] = True
        manifest["planned_combinations"] = [
            {"model": model, "variant": variant} for model, variant, _ in combinations
        ]
        write_json(run_dir / "manifest.json", manifest)
        summary = {**budget.to_dict(), "completed_keys": 0, "unsupported_variants": unsupported, "dry_run": True}
        write_json(run_dir / "summary.json", summary)
        return run_dir, summary

    from fire_agent_demo.control_planes.scenario_runner.service import run_scenario_request
    from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.adapter import adapt_fireagent_prediction
    from fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter import LLM_AGENT_BRAIN_SYSTEM_PROMPT
    from fire_agent_demo.shared.config import config_fingerprint, load_runtime_config
    from fire_agent_demo.shared.resources import load_resource_bundle
    from fire_agent_demo.shared.llm.contracts import sanitize_public_metadata

    resource_bundle = load_resource_bundle()
    runtime = load_runtime_config()
    manifest["resource_bundle_sha256"] = dict(getattr(resource_bundle, "manifest", {}) or {}).get("resource_bundle_sha256")
    manifest["runtime_config_sha256"] = config_fingerprint(runtime)
    manifest["prompt_sha256"] = sha256_json(LLM_AGENT_BRAIN_SYSTEM_PROMPT)
    write_json(run_dir / "manifest.json", manifest)

    consecutive_failures = 0
    for case in cases:
        case_id = str(case.get("case_id") or "")
        if not case_id:
            raise ValueError("every case requires case_id")
        for model, variant, profile in combinations:
            for repetition in range(1, repetitions + 1):
                key = f"{case_id}|{model}|{variant}|{repetition}"
                if key in completed:
                    continue
                try:
                    budget.before_request(output_token_limit=int(os.getenv("LLM_MAX_TOKENS", "1200")))
                except RuntimeError:
                    break
                agent_config = replace(
                    runtime.agent_brain,
                    default_mode="llm_api",
                    provider_id=str(provider.get("provider_id") or ""),
                    model=model,
                    reasoning_effort=variant,
                    store=False,
                    max_completion_tokens=None,
                    token_limit_parameter=str(profile.get("token_limit_parameter") or "max_tokens"),
                    request_protocol=str(profile.get("protocol") or "chat_completions"),
                    capability_profile_id=str(profile.get("capability_profile_id") or f"{model}:{variant}"),
                    reasoning_effort_binding=str(
                        profile.get("parameter_binding")
                        or profile.get("reasoning_binding")
                        or "none"
                    ),
                    supports_store=bool(profile.get("supports_store", False)),
                    temperature_supported=bool(
                        profile.get("temperature_supported")
                        if "temperature_supported" in profile
                        else profile.get("temperature_mode", "temperature=0") != "omit"
                    ),
                )
                effective_runtime = replace(runtime, agent_brain=agent_config)
                env_values = {
                    "LLM_PROVIDER_ID": str(provider.get("provider_id") or ""),
                    "LLM_MODEL": model,
                    "LLM_REASONING_EFFORT": variant,
                    "LLM_STORE": "false",
                    "LLM_REQUEST_PROTOCOL": agent_config.request_protocol,
                    "LLM_TOKEN_LIMIT_PARAMETER": agent_config.token_limit_parameter,
                }
                try:
                    with _temporary_llm_environment(env_values):
                        response = run_scenario_request(
                            scenario=_case_scenario(case),
                            scenario_id=case_id,
                            agent_brain_mode="llm_api",
                            dynamic_state=(case.get("dynamic_snapshots") or [None])[-1] if case.get("dynamic_snapshots") else None,
                            dynamic_source="provided_case" if case.get("dynamic_snapshots") else "none",
                            include_full_trace=True,
                            resource_bundle=resource_bundle,
                            runtime_config_obj=effective_runtime,
                        )
                    record = response.record
                    usage = _token_usage(record)
                    budget.completed(usage)
                    pipeline = record.get("pipeline_trace") or {}
                    agent = pipeline.get("agent_output") if isinstance(pipeline, dict) else {}
                    agent = agent if isinstance(agent, dict) else {}
                    canonical = record.get("canonical_prediction") or {}
                    envelope = (
                        agent.get("decision_envelope")
                        if isinstance(agent.get("decision_envelope"), Mapping)
                        else {}
                    )
                    decision_contract = {
                        "action_catalog_ids": [
                            str(item.get("action_id"))
                            for item in envelope.get("action_catalog") or []
                            if isinstance(item, Mapping) and item.get("action_id")
                        ],
                        "mandatory_action_ids": [
                            str(item) for item in envelope.get("mandatory_actions") or []
                        ],
                        "forbidden_action_ids": [
                            str(item) for item in envelope.get("forbidden_action_ids") or []
                        ],
                        "allowed_rule_ids": [
                            str(item) for item in envelope.get("allowed_rule_ids") or []
                        ],
                        "allowed_evidence_ids": [
                            str(item) for item in envelope.get("allowed_evidence_ids") or []
                        ],
                        "allowed_state_ids": [
                            str(item) for item in envelope.get("allowed_state_ids") or []
                        ],
                    }
                    external_prediction = adapt_fireagent_prediction(
                        canonical if isinstance(canonical, dict) else {},
                        system_name=f"live__{model.replace('/', '_')}__{variant}",
                    )
                    external_prediction.setdefault("metadata", {}).update(
                        {"agent_model": model, "reasoning_effort": variant, "repetition": repetition}
                    )
                    artifact = {
                        "schema_version": "live-agent-prediction-v1",
                        "case_id": case_id,
                        "model": model,
                        "agent_provider_id": str(provider.get("provider_id") or ""),
                        "variant": variant,
                        "repetition": repetition,
                        "capability_profile_id": agent_config.capability_profile_id,
                        "input_case": case,
                        "input_case_sha256": sha256_json(case),
                        "decision_envelope_sha256": sha256_json(agent.get("decision_envelope")),
                        "decision_contract": decision_contract,
                        "raw_response_sha256": sha256_json(agent.get("llm_decision")),
                        "validated_decision": agent.get("llm_decision"),
                        "fallback_used": bool(agent.get("fallback_used")),
                        "llm_status": agent.get("llm_status"),
                        "provider_metadata": sanitize_public_metadata(
                            agent.get("llm_provider_metadata") or {}
                        ),
                        "safety_result": pipeline.get("safety_result"),
                        "hitl_result": pipeline.get("hitl_result"),
                        "final_gate_result": pipeline.get("deterministic_final_response"),
                        "external_prediction": external_prediction,
                        "run_summary": record.get("summary"),
                        "usage": usage,
                        "latency_ms": (record.get("run_config") or {}).get("end_to_end_latency_ms"),
                        "real_world_execution_allowed": False,
                        "allow_persist": False,
                    }
                    append_jsonl(predictions_path, artifact)
                    consecutive_failures = 0
                except Exception as exc:  # The matrix checkpoints and moves on.
                    budget.failed()
                    consecutive_failures += 1
                    append_jsonl(
                        failures_path,
                        {
                            "case_id": case_id,
                            "model": model,
                            "variant": variant,
                            "repetition": repetition,
                            "error_type": type(exc).__name__,
                            "error_message_redacted": "prediction_generation_failed",
                        },
                    )
                completed.add(key)
                write_json(checkpoint_path, {"completed_keys": sorted(completed), "budget": budget.to_dict()})
                if consecutive_failures >= stop_after_failures:
                    budget.quota_stop_triggered = True
                    break
            if budget.quota_stop_triggered:
                break
        if budget.quota_stop_triggered:
            break

    manifest["working_tree_clean_at_end"] = not bool(_git("status", "--porcelain"))
    formal_prediction_run_valid = bool(
        formal
        and repetitions == 3
        and manifest["working_tree_clean_at_start"]
        and manifest["working_tree_clean_at_end"]
        and all(
            manifest.get(name)
            for name in (
                "dataset_sha256",
                "resource_bundle_sha256",
                "runtime_config_sha256",
                "provider_catalog_sha256",
                "capability_manifest_sha256",
                "prompt_sha256",
            )
        )
        and budget.requests_failed == 0
        and not budget.quota_stop_triggered
    )
    summary = {
        **budget.to_dict(),
        "completed_keys": len(completed),
        "unsupported_variants": unsupported,
        "formal": formal,
        "formal_prediction_run_valid": formal_prediction_run_valid,
    }
    write_json(run_dir / "summary.json", summary)
    manifest["head_sha"] = _git("rev-parse", "HEAD")
    manifest["completed_at"] = utc_now()
    write_json(run_dir / "manifest.json", manifest)
    return run_dir, summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", required=True)
    parser.add_argument("--provider-config", required=True)
    parser.add_argument("--experiment-config", default="configs/evaluation/live_model_capability_v1.yaml")
    parser.add_argument("--capabilities", default="outputs/live_model_evaluation/capabilities/agent_endpoint_capabilities.json")
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--variants", nargs="+", required=True)
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT / "predictions"))
    parser.add_argument("--run-id")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--formal", action="store_true")
    parser.add_argument("--confirm-paid-run", action="store_true")
    parser.add_argument("--max-requests", type=int, default=int(os.getenv("LIVE_API_MAX_REQUESTS", "20")))
    parser.add_argument("--max-total-tokens", type=int, default=int(os.getenv("LIVE_API_MAX_TOTAL_TOKENS", "200000")))
    parser.add_argument("--max-concurrency", type=int, default=int(os.getenv("LIVE_API_MAX_CONCURRENCY", "1")))
    parser.add_argument("--stop-after-failures", type=int, default=3)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    run_agent_brain_matrix(
        cases_path=args.cases, provider_config=args.provider_config,
        experiment_config=args.experiment_config, capability_manifest=args.capabilities,
        models=args.models, variants=args.variants, repetitions=args.repetitions,
        limit=args.limit, output_root=args.output_root, run_id=args.run_id,
        resume=args.resume, confirm_paid_run=args.confirm_paid_run, dry_run=args.dry_run,
        formal=args.formal, max_requests=args.max_requests,
        max_total_tokens=args.max_total_tokens, max_concurrency=args.max_concurrency,
        stop_after_failures=args.stop_after_failures,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
