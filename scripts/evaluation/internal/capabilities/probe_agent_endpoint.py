"""Probe OpenAI-compatible Agent Brain model/effort capabilities via the SDK path."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Mapping

import httpx

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.evaluation.internal._live_common import (  # noqa: E402
    BudgetGuard,
    DEFAULT_OUTPUT_ROOT,
    load_yaml,
    normalize_base_url,
    require_paid_run_confirmation,
    sha256_json,
    utc_now,
    write_json,
)
from fire_agent_demo.shared.llm.probe import (  # noqa: E402
    attempt_sdk_capability_probe,
    iter_probe_matrix,
    openai_sdk_version,
)

DEFAULT_OUTPUT = DEFAULT_OUTPUT_ROOT / "capabilities/agent_endpoint_capabilities.json"
PROBE_MATRIX = iter_probe_matrix()


def _dry_run_record(model: str, variant: str) -> dict[str, Any]:
    return {
        "model_requested": model,
        "variant_requested": variant,
        "protocol": None,
        "reasoning_binding": None,
        "parameter_binding": None,
        "token_limit_parameter": None,
        "temperature_mode": None,
        "store_mode": None,
        "temperature_supported": None,
        "supports_store": False,
        "store_requested_false": True,
        "sdk_version": openai_sdk_version(),
        "sdk_call_constructed": False,
        "sdk_parameter_accepted": False,
        "http_request_sent": False,
        "http_status": None,
        "endpoint_response_accepted": False,
        "response_schema_valid": False,
        "supported": False,
        "response_model": None,
        "provider_claimed_model_id": None,
        "provider_identity_verified": False,
        "model_identity_match": False,
        "usage_available": False,
        "request_id_present": False,
        "finish_reason": None,
        "latency_ms": None,
        "error_stage": "dry_run",
        "error_type": "dry_run",
        "error_message_redacted": "request_not_sent",
        "capability_profile_id": None,
        "tested_at": utc_now(),
    }


def _unsupported_variant_record(model: str, variant: str) -> dict[str, Any]:
    record = _dry_run_record(model, variant)
    record.update(
        error_stage="catalog",
        error_type="not_declared",
        error_message_redacted="variant_not_in_catalog",
    )
    return record


def _finalize_attempt_record(attempt: Mapping[str, Any]) -> dict[str, Any]:
    payload = dict(attempt)
    payload["tested_at"] = utc_now()
    payload["provider_identity_verified"] = False
    return payload


def probe_agent_endpoint(
    *,
    provider_config: str | Path,
    models: list[str],
    variants: list[str],
    output: str | Path = DEFAULT_OUTPUT,
    confirm_paid_run: bool = False,
    dry_run: bool = False,
    request_models: bool = False,
    max_requests: int = 20,
    max_total_tokens: int = 200000,
    resume: bool = False,
    stop_after_failures: int = 3,
    transport: httpx.BaseTransport | None = None,
    sync_client: Any = None,
    environment: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    if stop_after_failures < 1:
        raise ValueError("stop_after_failures must be positive")
    env = os.environ if environment is None else environment
    try:
        catalog = load_yaml(provider_config)
        provider = dict(catalog.get("provider") or {})
        if provider.get("adapter") != "openai_compatible":
            raise ValueError("agent probe requires openai_compatible provider")
        base_env = str(provider.get("base_url_env") or "LLM_BASE_URL")
        key_env = str(provider.get("api_key_env") or "LLM_API_KEY")
        if key_env != "LLM_API_KEY" or base_env != "LLM_BASE_URL":
            raise ValueError("agent provider credentials must use LLM_* environment variables")
        base_value = str(env.get(base_env) or "")
        if dry_run and not base_value:
            base_value = "https://redacted.invalid/v1"
        base_url = normalize_base_url(base_value)
        api_key = str(env.get(key_env) or "")
        if not dry_run and not api_key:
            raise ValueError("missing LLM_API_KEY")
        declared_models = dict(catalog.get("models") or {})
        extra_headers = {
            str(name): str(value)
            for name, value in dict(provider.get("extra_headers") or {}).items()
        }
        forbidden_headers = {
            "authorization",
            "x-api-key",
            "api-key",
            "proxy-authorization",
        }
        if any(name.lower() in forbidden_headers for name in extra_headers):
            raise ValueError("provider extra_headers must not contain credentials")
        for model in models:
            if model not in declared_models:
                raise ValueError(f"model not present in provider catalog: {model}")
    except (OSError, ValueError) as exc:
        raise ValueError(f"malformed agent probe configuration: {exc.__class__.__name__}") from exc

    if not dry_run:
        require_paid_run_confirmation(confirm_paid_run, env)

    provider_id = str(provider.get("provider_id") or "")
    planned = len(models) * len(variants) * len(PROBE_MATRIX) + (1 if request_models else 0)
    budget = BudgetGuard(max_requests=max_requests, max_total_tokens=max_total_tokens)
    budget.requests_planned = planned
    result: dict[str, Any] = {
        "schema_version": "agent-endpoint-capabilities-v1",
        "provider_id": provider_id,
        "endpoint_label": str(provider.get("endpoint_label") or provider_id),
        "endpoint_sha256": sha256_json({"base_url": base_url}),
        "provider_identity_verified": False,
        "sdk_version": openai_sdk_version(),
        "dry_run": dry_run,
        "records": [],
        "models_endpoint": None,
        "exit_status": "pending",
    }
    completed_keys: set[tuple[str, str]] = set()
    if resume and not dry_run and Path(output).exists():
        existing = json.loads(Path(output).read_text(encoding="utf-8"))
        if (
            existing.get("schema_version") != result["schema_version"]
            or existing.get("provider_id") != result["provider_id"]
            or existing.get("endpoint_sha256") != result["endpoint_sha256"]
        ):
            raise ValueError("resume capability manifest does not match endpoint")
        result = existing
        result["dry_run"] = False
        result.setdefault("sdk_version", openai_sdk_version())
        budget.restore(dict(result.get("budget") or {}))
        budget.requests_planned = planned
        completed_keys = {
            (str(row.get("model_requested")), str(row.get("variant_requested")))
            for row in result.get("records") or []
            if isinstance(row, Mapping)
        }
    if dry_run:
        for model in models:
            for variant in variants:
                result["records"].append(_dry_run_record(model, variant))
        result["budget"] = budget.to_dict()
        result["capability_manifest_sha256"] = sha256_json(result["records"])
        result["exit_status"] = "dry_run"
        write_json(output, result)
        return result

    http_client: httpx.Client | None = None
    owns_http_client = False
    if sync_client is None:
        timeout = httpx.Timeout(connect=15, read=180, write=30, pool=15)
        http_client = httpx.Client(timeout=timeout, transport=transport)
        owns_http_client = True

    authentication_failure = False
    budget_exhausted_before_success = False
    any_supported = False
    try:
        if request_models and result.get("models_endpoint") is None:
            try:
                budget.before_request(output_token_limit=1)
            except RuntimeError:
                budget_exhausted_before_success = True
            else:
                started_models = time.perf_counter()
                try:
                    if sync_client is not None and hasattr(sync_client, "models"):
                        listed = sync_client.models.list()
                        status = 200 if listed is not None else 500
                    else:
                        assert http_client is not None
                        response = http_client.get("/models")
                        status = response.status_code
                    if status == 200:
                        budget.completed(None)
                    else:
                        budget.failed()
                        if status in {401, 403}:
                            authentication_failure = True
                    result["models_endpoint"] = {
                        "http_status": status,
                        "available": status == 200,
                        "latency_ms": round((time.perf_counter() - started_models) * 1000, 3),
                    }
                except Exception:
                    budget.failed()
                    result["models_endpoint"] = {
                        "available": False,
                        "error_type": "transport_error",
                    }

        consecutive_failures = 0
        failure_stop_triggered = False
        for model in models:
            allowed_variants = set(declared_models[model].get("variants") or [])
            for variant in variants:
                if (model, variant) in completed_keys:
                    if any(
                        isinstance(row, Mapping)
                        and row.get("model_requested") == model
                        and row.get("variant_requested") == variant
                        and row.get("supported")
                        for row in result.get("records") or []
                    ):
                        any_supported = True
                    continue
                if variant not in allowed_variants:
                    result["records"].append(_unsupported_variant_record(model, variant))
                    completed_keys.add((model, variant))
                    consecutive_failures += 1
                    if consecutive_failures >= stop_after_failures:
                        failure_stop_triggered = True
                        break
                    continue

                frozen: dict[str, Any] | None = None
                last_attempt: dict[str, Any] | None = None
                for (
                    protocol,
                    binding,
                    token_parameter,
                    temperature_mode,
                    store_mode,
                ) in PROBE_MATRIX:
                    try:
                        budget.before_request(output_token_limit=64)
                    except RuntimeError:
                        budget_exhausted_before_success = not any_supported
                        if last_attempt is None:
                            last_attempt = {
                                "model_requested": model,
                                "variant_requested": variant,
                                "protocol": protocol,
                                "reasoning_binding": binding,
                                "parameter_binding": binding,
                                "token_limit_parameter": token_parameter,
                                "temperature_mode": temperature_mode,
                                "store_mode": store_mode,
                                "sdk_version": result["sdk_version"],
                                "sdk_call_constructed": False,
                                "sdk_parameter_accepted": False,
                                "http_request_sent": False,
                                "http_status": None,
                                "endpoint_response_accepted": False,
                                "response_schema_valid": False,
                                "supported": False,
                                "response_model": None,
                                "provider_claimed_model_id": None,
                                "provider_identity_verified": False,
                                "model_identity_match": False,
                                "usage_available": False,
                                "request_id_present": False,
                                "finish_reason": None,
                                "latency_ms": None,
                                "error_stage": "budget",
                                "error_type": "budget_exhausted",
                                "error_message_redacted": "request_budget_exhausted",
                                "capability_profile_id": None,
                            }
                        break

                    attempt = attempt_sdk_capability_probe(
                        model=model,
                        variant=variant,
                        protocol=protocol,
                        reasoning_binding=binding,
                        token_limit_parameter=token_parameter,
                        temperature_mode=temperature_mode,
                        store_mode=store_mode,
                        base_url=base_url,
                        api_key=api_key,
                        provider_id=provider_id,
                        extra_headers=extra_headers,
                        max_tokens=64,
                        sync_client=sync_client,
                        http_client=http_client,
                    )
                    last_attempt = attempt.to_public_dict()
                    if attempt.error_type == "authentication_failure":
                        authentication_failure = True
                        budget.failed()
                        break
                    if attempt.supported:
                        budget.completed(attempt.usage)
                        frozen = _finalize_attempt_record(last_attempt)
                        break
                    if attempt.error_type in {
                        "unsupported_parameter",
                        "sdk_parameter_rejected",
                    }:
                        budget.failed()
                        continue
                    if attempt.error_type == "malformed_response":
                        budget.failed()
                        continue
                    budget.failed()
                    # Hard transport / HTTP failures stop the matrix for this pair.
                    break

                if frozen is not None:
                    result["records"].append(frozen)
                    any_supported = True
                    consecutive_failures = 0
                else:
                    record = _finalize_attempt_record(
                        last_attempt
                        or {
                            "model_requested": model,
                            "variant_requested": variant,
                            "supported": False,
                            "sdk_version": result["sdk_version"],
                            "error_type": "unsupported",
                            "error_message_redacted": "no_supported_capability_profile",
                            "error_stage": "matrix",
                            "sdk_call_constructed": False,
                            "sdk_parameter_accepted": False,
                            "http_request_sent": False,
                            "endpoint_response_accepted": False,
                            "response_schema_valid": False,
                            "provider_identity_verified": False,
                            "model_identity_match": False,
                            "usage_available": False,
                            "request_id_present": False,
                        }
                    )
                    result["records"].append(record)
                    consecutive_failures += 1
                completed_keys.add((model, variant))
                if authentication_failure:
                    break
                if consecutive_failures >= stop_after_failures:
                    failure_stop_triggered = True
                    break
                if budget.quota_stop_triggered:
                    budget_exhausted_before_success = not any_supported
                    break
            if (
                authentication_failure
                or budget.quota_stop_triggered
                or failure_stop_triggered
            ):
                break
    finally:
        if owns_http_client and http_client is not None:
            http_client.close()

    result["failure_stop_triggered"] = failure_stop_triggered
    result["budget"] = budget.to_dict()
    result["capability_manifest_sha256"] = sha256_json(result["records"])
    if authentication_failure and not any_supported:
        result["exit_status"] = "authentication_failure"
    elif budget_exhausted_before_success and not any_supported:
        result["exit_status"] = "budget_exhausted"
    elif any_supported:
        result["exit_status"] = "supported"
    else:
        result["exit_status"] = "all_unsupported"
    write_json(output, result)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-config", required=True)
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--variants", nargs="+", required=True)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--request-models", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--confirm-paid-run", action="store_true")
    parser.add_argument("--max-requests", type=int, default=int(os.getenv("LIVE_API_MAX_REQUESTS", "20")))
    parser.add_argument("--max-total-tokens", type=int, default=int(os.getenv("LIVE_API_MAX_TOTAL_TOKENS", "200000")))
    parser.add_argument("--max-concurrency", type=int, default=int(os.getenv("LIVE_API_MAX_CONCURRENCY", "1")))
    parser.add_argument("--stop-after-failures", type=int, default=3)
    return parser


def _exit_code_for_result(result: Mapping[str, Any]) -> int:
    status = str(result.get("exit_status") or "")
    if status == "supported":
        return 0
    if status == "all_unsupported":
        return 2
    if status == "authentication_failure":
        return 3
    if status == "budget_exhausted":
        return 4
    if status == "dry_run":
        return 0
    return 2


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.max_concurrency != 1:
        raise ValueError("probe concurrency must remain 1")
    try:
        result = probe_agent_endpoint(
            provider_config=args.provider_config,
            models=args.models,
            variants=args.variants,
            output=args.output,
            confirm_paid_run=args.confirm_paid_run,
            dry_run=args.dry_run,
            request_models=args.request_models,
            max_requests=args.max_requests,
            max_total_tokens=args.max_total_tokens,
            resume=args.resume,
            stop_after_failures=args.stop_after_failures,
        )
    except ValueError:
        return 5
    return _exit_code_for_result(result)


if __name__ == "__main__":
    raise SystemExit(main())
