"""Probe OpenAI-compatible Agent Brain model/effort capabilities safely."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Mapping

import httpx

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.evaluation.live_models._common import (  # noqa: E402
    BudgetGuard,
    DEFAULT_OUTPUT_ROOT,
    endpoint_url,
    load_yaml,
    normalize_base_url,
    public_error,
    require_paid_run_confirmation,
    sha256_json,
    utc_now,
    write_json,
)

PROBE_PROMPT = "Return only this JSON object: {\"probe\":\"ok\"}"
DEFAULT_OUTPUT = DEFAULT_OUTPUT_ROOT / "capabilities/agent_endpoint_capabilities.json"


def _usage(payload: Mapping[str, Any]) -> dict[str, Any] | None:
    value = payload.get("usage")
    return dict(value) if isinstance(value, Mapping) else None


def _record_base(model: str, variant: str) -> dict[str, Any]:
    return {
        "model_requested": model,
        "variant_requested": variant,
        "protocol": "chat_completions",
        "parameter_binding": None,
        "token_limit_parameter": "max_tokens",
        "http_status": None,
        "supported": False,
        "response_model": None,
        "model_identity_match": False,
        "finish_reason": None,
        "usage_available": False,
        "request_id_present": False,
        "latency_ms": None,
        "store_requested_false": True,
        "supports_store": False,
        "temperature_supported": True,
        "error_type": None,
        "error_message_redacted": None,
        "tested_at": utc_now(),
        "provider_claimed_model_id": None,
        "provider_identity_verified": False,
    }


def _request_body(model: str, variant: str, binding: str, *, max_tokens: int) -> dict[str, Any]:
    if binding == "responses_reasoning":
        return {
            "model": model,
            "input": [{"role": "user", "content": PROBE_PROMPT}],
            "reasoning": {"effort": variant},
            "temperature": 0,
            "max_output_tokens": max_tokens,
            "store": False,
            "stream": False,
        }
    body: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": PROBE_PROMPT}],
        "temperature": 0,
        "max_tokens": max_tokens,
        "store": False,
        "stream": False,
    }
    # ``extra_body`` is an SDK call binding; the SDK flattens its values into
    # the HTTP body. The proxy must never receive a literal ``extra_body`` key.
    if binding in {"top_level", "extra_body"}:
        body["reasoning_effort"] = variant
    return body


def _response_content(payload: Mapping[str, Any], protocol: str) -> tuple[str, Mapping[str, Any]]:
    if protocol == "responses":
        content = payload.get("output_text")
        if not isinstance(content, str):
            parts: list[str] = []
            for output in payload.get("output") or []:
                if not isinstance(output, Mapping):
                    continue
                for item in output.get("content") or []:
                    if not isinstance(item, Mapping):
                        continue
                    text = item.get("text")
                    if item.get("type") in {"output_text", "text"} and isinstance(text, str):
                        parts.append(text)
            content = "".join(parts)
        if not content:
            raise TypeError("output_text")
        return content, {}
    choice = payload["choices"][0]
    content = choice["message"]["content"]
    if not isinstance(content, str):
        raise TypeError("content")
    return content, choice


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
    environment: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    if stop_after_failures < 1:
        raise ValueError("stop_after_failures must be positive")
    env = os.environ if environment is None else environment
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
    if not dry_run:
        require_paid_run_confirmation(confirm_paid_run, env)

    declared_models = dict(catalog.get("models") or {})
    for model in models:
        if model not in declared_models:
            raise ValueError(f"model not present in provider catalog: {model}")
    planned = len(models) * len(variants) * 3 + (1 if request_models else 0)
    budget = BudgetGuard(max_requests=max_requests, max_total_tokens=max_total_tokens)
    budget.requests_planned = planned
    result: dict[str, Any] = {
        "schema_version": "agent-endpoint-capabilities-v1",
        "provider_id": str(provider.get("provider_id") or ""),
        "endpoint_label": str(provider.get("endpoint_label") or provider.get("provider_id") or ""),
        "endpoint_sha256": sha256_json({"base_url": base_url}),
        "provider_identity_verified": False,
        "dry_run": dry_run,
        "records": [],
        "models_endpoint": None,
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
                record = _record_base(model, variant)
                record.update(error_type="dry_run", error_message_redacted="request_not_sent")
                result["records"].append(record)
        result["budget"] = budget.to_dict()
        result["capability_manifest_sha256"] = sha256_json(result["records"])
        write_json(output, result)
        return result

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    timeout = httpx.Timeout(connect=15, read=180, write=30, pool=15)
    with httpx.Client(timeout=timeout, transport=transport) as client:
        if request_models and result.get("models_endpoint") is None:
            budget.before_request(output_token_limit=1)
            started = time.perf_counter()
            try:
                response = client.get(endpoint_url(base_url, "models"), headers=headers)
                if response.status_code == 200:
                    budget.completed(None)
                else:
                    budget.failed()
                result["models_endpoint"] = {
                    "http_status": response.status_code,
                    "available": response.status_code == 200,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 3),
                }
            except httpx.HTTPError:
                budget.failed()
                result["models_endpoint"] = {"available": False, "error_type": "transport_error"}
        consecutive_failures = 0
        failure_stop_triggered = False
        for model in models:
            allowed_variants = set(declared_models[model].get("variants") or [])
            for variant in variants:
                if (model, variant) in completed_keys:
                    continue
                record = _record_base(model, variant)
                if variant not in allowed_variants:
                    record.update(error_type="not_declared", error_message_redacted="variant_not_in_catalog")
                    result["records"].append(record)
                    completed_keys.add((model, variant))
                    continue
                for binding, protocol, path in (
                    ("top_level", "chat_completions", "chat/completions"),
                    ("extra_body", "chat_completions", "chat/completions"),
                    ("responses_reasoning", "responses", "responses"),
                ):
                    started = time.perf_counter()
                    try:
                        budget.before_request(output_token_limit=64)
                        response = client.post(
                            endpoint_url(base_url, path),
                            headers=headers,
                            json=_request_body(model, variant, binding, max_tokens=64),
                        )
                        record["http_status"] = response.status_code
                        record["latency_ms"] = round((time.perf_counter() - started) * 1000, 3)
                        if response.status_code != 200:
                            budget.failed()
                            record["error_type"] = "unsupported_parameter" if response.status_code in {400, 422} else "http_error"
                            record["error_message_redacted"] = public_error(record["error_type"], status_code=response.status_code)
                            if response.status_code in {400, 422}:
                                continue
                            break
                        try:
                            payload = response.json()
                            content, choice = _response_content(payload, protocol)
                            parsed_content = json.loads(content)
                            if not isinstance(parsed_content, dict) or parsed_content.get("probe") != "ok":
                                raise ValueError("probe_json_schema_invalid")
                        except (ValueError, KeyError, IndexError, TypeError):
                            budget.failed()
                            record.update(error_type="malformed_response", error_message_redacted="response_schema_invalid")
                            break
                        usage = _usage(payload)
                        budget.completed(usage)
                        response_model = str(payload.get("model") or "") or None
                        request_id = response.headers.get("x-request-id") or payload.get("id")
                        record.update(
                            parameter_binding=binding,
                            supported=True,
                            token_limit_parameter=(
                                "max_completion_tokens"
                                if protocol == "responses"
                                else "max_tokens"
                            ),
                            response_model=response_model,
                            model_identity_match=response_model == model,
                            protocol=protocol,
                            finish_reason=choice.get("finish_reason") if isinstance(choice, Mapping) else None,
                            usage_available=usage is not None,
                            request_id_present=bool(request_id),
                            supports_store=True,
                            error_type=None,
                            error_message_redacted=None,
                            provider_claimed_model_id=response_model,
                            capability_profile_id=f"{model}:{variant}:{binding}",
                        )
                        break
                    except httpx.TimeoutException:
                        budget.failed()
                        record.update(error_type="timeout", error_message_redacted="request_timed_out")
                        break
                    except httpx.HTTPError:
                        budget.failed()
                        record.update(error_type="connection_failure", error_message_redacted="endpoint_connection_failed")
                        break
                    except RuntimeError as exc:
                        record.update(error_type=str(exc), error_message_redacted=str(exc))
                        break
                result["records"].append(record)
                completed_keys.add((model, variant))
                consecutive_failures = (
                    0 if record.get("supported") else consecutive_failures + 1
                )
                if consecutive_failures >= stop_after_failures:
                    failure_stop_triggered = True
                    break
                if budget.quota_stop_triggered:
                    break
            if budget.quota_stop_triggered or failure_stop_triggered:
                break
    result["failure_stop_triggered"] = failure_stop_triggered
    result["budget"] = budget.to_dict()
    result["capability_manifest_sha256"] = sha256_json(result["records"])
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


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.max_concurrency != 1:
        raise ValueError("probe concurrency must remain 1")
    probe_agent_endpoint(
        provider_config=args.provider_config, models=args.models, variants=args.variants,
        output=args.output, confirm_paid_run=args.confirm_paid_run, dry_run=args.dry_run,
        request_models=args.request_models, max_requests=args.max_requests,
        max_total_tokens=args.max_total_tokens, resume=args.resume,
        stop_after_failures=args.stop_after_failures,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
