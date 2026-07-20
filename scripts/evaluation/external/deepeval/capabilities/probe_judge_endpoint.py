"""Probe Judge OpenAI Chat Completions and Anthropic Messages protocols."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Mapping

import httpx

REPO_ROOT = Path(__file__).resolve().parents[5]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.evaluation.external.deepeval._live_common import (  # noqa: E402
    BudgetGuard,
    DEFAULT_OUTPUT_ROOT,
    endpoint_url,
    normalize_base_url,
    public_error,
    require_paid_run_confirmation,
    sha256_json,
    utc_now,
    write_json,
)

DEFAULT_OUTPUT = DEFAULT_OUTPUT_ROOT / "capabilities/judge_endpoint_capabilities.json"
PROBE_PROMPT = 'Return only JSON: {"score":1,"reason":"ok"}'
ADAPTER_PRIORITY = ("openai_compatible", "anthropic_compatible")


def _protocol_spec(adapter: str, model: str, anthropic_version: str) -> tuple[str, dict[str, str], dict[str, Any]]:
    if adapter == "openai_compatible":
        return (
            "chat/completions",
            {"authentication_scheme": "bearer"},
            {
                "model": model,
                "messages": [{"role": "user", "content": PROBE_PROMPT}],
                "temperature": 0,
                "max_tokens": 128,
                "store": False,
            },
        )
    return (
        "messages",
        {"authentication_scheme": "x-api-key", "anthropic-version": anthropic_version},
        {
            "model": model,
            "max_tokens": 128,
            "temperature": 0,
            "system": "Return one JSON object and no markdown.",
            "messages": [{"role": "user", "content": PROBE_PROMPT}],
        },
    )


def _parse_response(adapter: str, payload: Mapping[str, Any]) -> tuple[str, str | None]:
    if adapter == "openai_compatible":
        content = payload["choices"][0]["message"]["content"]
    else:
        blocks = payload["content"]
        content = "".join(
            str(block.get("text") or "")
            for block in blocks
            if isinstance(block, Mapping) and block.get("type") == "text"
        )
    if not isinstance(content, str) or not content.strip():
        raise ValueError("empty_content")
    parsed = json.loads(content)
    if not isinstance(parsed, dict) or "score" not in parsed:
        raise ValueError("probe_json_schema_invalid")
    response_model = str(payload.get("model") or "") or None
    return content, response_model


async def _async_request(
    *,
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    transport: httpx.AsyncBaseTransport | None,
) -> tuple[int, dict[str, Any], float]:
    started = time.perf_counter()
    timeout = httpx.Timeout(connect=15, read=180, write=30, pool=15)
    async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
        response = await client.post(url, headers=headers, json=body)
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    return response.status_code, payload, round((time.perf_counter() - started) * 1000, 3)


def _selection_reason(
    *,
    selected: str | None,
    supported_adapters: list[str],
) -> str | None:
    if not selected:
        return None
    if len(supported_adapters) > 1:
        return (
            f"selected_{selected}_by_priority_over_"
            + "_and_".join(item for item in supported_adapters if item != selected)
        )
    return f"selected_{selected}_only_supported_adapter"


def probe_judge_endpoint(
    *,
    output: str | Path = DEFAULT_OUTPUT,
    judge_model: str | None = None,
    confirm_paid_run: bool = False,
    dry_run: bool = False,
    max_requests: int = 20,
    max_total_tokens: int = 200000,
    resume: bool = False,
    stop_after_failures: int = 3,
    sync_transport: httpx.BaseTransport | None = None,
    async_transport: httpx.AsyncBaseTransport | None = None,
    environment: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    if stop_after_failures < 1:
        raise ValueError("stop_after_failures must be positive")
    env = os.environ if environment is None else environment
    model = str(judge_model or env.get("DEEPEVAL_JUDGE_MODEL") or "").strip()
    result: dict[str, Any] = {
        "schema_version": "judge-endpoint-capabilities-v1",
        "provider_id": str(env.get("DEEPEVAL_JUDGE_PROVIDER_ID") or "").strip(),
        "provider_identity_verified": False,
        "selected_adapter": None,
        "multiple_protocols_supported": False,
        "selection_reason": None,
        "protocol_result": "judge_model_unresolved" if not model else "pending",
        "tested_at": utc_now(),
        "records": [],
        "exit_status": "judge_model_unresolved" if not model else "pending",
    }
    if not model:
        write_json(output, result)
        return result
    try:
        base_value = str(env.get("DEEPEVAL_JUDGE_BASE_URL") or "")
        key = str(env.get("DEEPEVAL_JUDGE_API_KEY") or "")
        if dry_run and not base_value:
            base_value = "https://redacted.invalid/v1"
        base_url = normalize_base_url(base_value)
        if not dry_run and not key:
            raise ValueError("missing DEEPEVAL_JUDGE_API_KEY")
    except (OSError, ValueError) as exc:
        raise ValueError(f"malformed judge probe configuration: {exc.__class__.__name__}") from exc

    if not dry_run:
        require_paid_run_confirmation(confirm_paid_run, env)
    result["endpoint_label"] = str(env.get("DEEPEVAL_JUDGE_PROVIDER_ID") or "judge_proxy")
    result["endpoint_sha256"] = sha256_json({"base_url": base_url})
    budget = BudgetGuard(max_requests=max_requests, max_total_tokens=max_total_tokens)
    budget.requests_planned = 4
    completed_adapters: set[str] = set()
    if resume and not dry_run and Path(output).exists():
        existing = json.loads(Path(output).read_text(encoding="utf-8"))
        if (
            existing.get("schema_version") != result["schema_version"]
            or existing.get("endpoint_sha256") != result["endpoint_sha256"]
            or any(
                str(row.get("model_requested") or "") != model
                for row in existing.get("records") or []
                if isinstance(row, Mapping)
            )
        ):
            raise ValueError("resume Judge capability manifest does not match endpoint")
        result = existing
        budget.restore(dict(result.get("budget") or {}))
        budget.requests_planned = 4
        completed_adapters = {
            str(row.get("adapter_tested") or "")
            for row in result.get("records") or []
            if isinstance(row, Mapping)
        }

    consecutive_failures = 0
    failure_stop_triggered = False
    authentication_failure = False
    for adapter in ADAPTER_PRIORITY:
        if adapter in completed_adapters:
            continue
        path, metadata, body = _protocol_spec(
            adapter,
            model,
            str(env.get("DEEPEVAL_JUDGE_ANTHROPIC_VERSION") or "2023-06-01"),
        )
        record: dict[str, Any] = {
            "adapter_tested": adapter,
            "endpoint_path": f"/{path}",
            "authentication_scheme": metadata["authentication_scheme"],
            "model_requested": model,
            "response_model": None,
            "schema_valid": False,
            "sync_supported": False,
            "async_supported": False,
            "latency_ms": None,
            "error_type": None,
            "error_message_redacted": None,
            "selected_adapter": None,
            "provider_identity_verified": False,
        }
        if dry_run:
            record.update(error_type="dry_run", error_message_redacted="requests_not_sent")
            result["records"].append(record)
            completed_adapters.add(adapter)
            continue
        headers = {"Content-Type": "application/json"}
        if adapter == "openai_compatible":
            headers["Authorization"] = f"Bearer {key}"
        else:
            headers["x-api-key"] = key
            headers["anthropic-version"] = metadata["anthropic-version"]
        url = endpoint_url(base_url, path)
        try:
            budget.before_request(output_token_limit=128)
            started = time.perf_counter()
            with httpx.Client(
                timeout=httpx.Timeout(connect=15, read=180, write=30, pool=15),
                transport=sync_transport,
            ) as client:
                response = client.post(url, headers=headers, json=body)
            record["latency_ms"] = round((time.perf_counter() - started) * 1000, 3)
            if response.status_code != 200:
                budget.failed()
                if response.status_code in {401, 403}:
                    authentication_failure = True
                    record["error_type"] = "authentication_failure"
                else:
                    record["error_type"] = "http_error"
                record["error_message_redacted"] = public_error(
                    record["error_type"], status_code=response.status_code
                )
                result["records"].append(record)
                completed_adapters.add(adapter)
                consecutive_failures += 1
                if consecutive_failures >= stop_after_failures:
                    failure_stop_triggered = True
                    break
                continue
            payload = response.json()
            _, response_model = _parse_response(adapter, payload)
            budget.completed(payload.get("usage") if isinstance(payload, Mapping) else None)
            record.update(sync_supported=True, schema_valid=True, response_model=response_model)

            budget.before_request(output_token_limit=128)
            status, async_payload, async_latency = asyncio.run(
                _async_request(url=url, headers=headers, body=body, transport=async_transport)
            )
            record["latency_ms"] = round((record["latency_ms"] + async_latency) / 2, 3)
            if status == 200:
                _parse_response(adapter, async_payload)
                budget.completed(async_payload.get("usage") if isinstance(async_payload, Mapping) else None)
                record["async_supported"] = True
            else:
                budget.failed()
                if status in {401, 403}:
                    authentication_failure = True
                    record["error_type"] = "authentication_failure"
                else:
                    record["error_type"] = "async_http_error"
                record["error_message_redacted"] = public_error(
                    record["error_type"], status_code=status
                )
            if record["sync_supported"] and record["async_supported"] and record["schema_valid"]:
                record["selected_adapter"] = adapter
        except (ValueError, KeyError, IndexError, TypeError):
            budget.failed()
            record.update(
                error_type="malformed_judge_json",
                error_message_redacted="judge_response_schema_invalid",
                schema_valid=False,
            )
        except httpx.TimeoutException:
            budget.failed()
            record.update(error_type="timeout", error_message_redacted="request_timed_out")
        except httpx.HTTPError:
            budget.failed()
            record.update(
                error_type="connection_failure",
                error_message_redacted="endpoint_connection_failed",
            )
        except RuntimeError as exc:
            record.update(error_type=str(exc), error_message_redacted=str(exc))
        result["records"].append(record)
        completed_adapters.add(adapter)
        consecutive_failures = (
            0 if record.get("selected_adapter") else consecutive_failures + 1
        )
        if consecutive_failures >= stop_after_failures:
            failure_stop_triggered = True
            break

    supported_adapters = [
        str(row["adapter_tested"])
        for row in result["records"]
        if row.get("sync_supported")
        and row.get("async_supported")
        and row.get("schema_valid")
    ]
    selected = next(
        (adapter for adapter in ADAPTER_PRIORITY if adapter in supported_adapters),
        None,
    )
    for row in result["records"]:
        row["selected_adapter"] = selected if row.get("adapter_tested") == selected else None
    result["selected_adapter"] = selected
    result["multiple_protocols_supported"] = len(supported_adapters) > 1
    result["selection_reason"] = _selection_reason(
        selected=selected, supported_adapters=supported_adapters
    )
    if dry_run:
        result["protocol_result"] = "dry_run"
        result["exit_status"] = "dry_run"
    elif selected:
        result["protocol_result"] = "resolved"
        result["exit_status"] = "resolved"
    elif authentication_failure:
        result["protocol_result"] = "authentication_failure"
        result["exit_status"] = "authentication_failure"
    elif budget.quota_stop_triggered or any(
        "budget" in str(row.get("error_type") or "").lower()
        or "exhausted" in str(row.get("error_type") or "").lower()
        for row in result["records"]
    ):
        result["protocol_result"] = "budget_exhausted"
        result["exit_status"] = "budget_exhausted"
    else:
        result["protocol_result"] = "unresolved"
        result["exit_status"] = "both_protocols_unresolved"
    result["failure_stop_triggered"] = failure_stop_triggered
    result["budget"] = budget.to_dict()
    result["capability_manifest_sha256"] = sha256_json(result["records"])
    write_json(output, result)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--judge-model")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--confirm-paid-run", action="store_true")
    parser.add_argument("--max-requests", type=int, default=int(os.getenv("LIVE_API_MAX_REQUESTS", "20")))
    parser.add_argument("--max-total-tokens", type=int, default=int(os.getenv("LIVE_API_MAX_TOTAL_TOKENS", "200000")))
    parser.add_argument("--max-concurrency", type=int, default=int(os.getenv("LIVE_API_MAX_CONCURRENCY", "1")))
    parser.add_argument("--stop-after-failures", type=int, default=3)
    return parser


def _exit_code_for_result(result: Mapping[str, Any]) -> int:
    status = str(result.get("exit_status") or result.get("protocol_result") or "")
    if status in {"resolved", "dry_run"} or result.get("selected_adapter"):
        return 0
    if status == "judge_model_unresolved":
        return 2
    if status in {"both_protocols_unresolved", "unresolved"}:
        return 3
    if status == "authentication_failure":
        return 4
    if status == "malformed_config":
        return 5
    if status == "budget_exhausted":
        return 6
    return 3


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.max_concurrency != 1:
        raise ValueError("probe concurrency must remain 1")
    try:
        result = probe_judge_endpoint(
            output=args.output,
            judge_model=args.judge_model,
            confirm_paid_run=args.confirm_paid_run,
            dry_run=args.dry_run,
            max_requests=args.max_requests,
            max_total_tokens=args.max_total_tokens,
            resume=args.resume,
            stop_after_failures=args.stop_after_failures,
        )
    except ValueError:
        return 5
    except RuntimeError as exc:
        if "budget" in str(exc).lower() or "exhausted" in str(exc).lower():
            return 6
        raise
    return _exit_code_for_result(result)


if __name__ == "__main__":
    raise SystemExit(main())
