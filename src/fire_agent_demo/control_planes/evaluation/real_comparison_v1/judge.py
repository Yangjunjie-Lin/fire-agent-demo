"""Audited DeepEval judge transport with mandatory protocol probing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from threading import Lock, local
import time
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from fire_agent_demo.shared.offline_guard import assert_offline_transport_allowed

try:
    from deepeval.models import DeepEvalBaseLLM
except ImportError:  # pragma: no cover - formal preflight rejects this state.
    class DeepEvalBaseLLM:  # type: ignore[no-redef]
        pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _safe_base_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("judge base URL must be HTTP(S) with a host")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("judge base URL must not contain credentials, query, or fragment")
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path.rstrip("/"), "", ""))


def _endpoint(base_url: str, suffix: str) -> str:
    base = _safe_base_url(base_url)
    if base.endswith(suffix):
        return base
    return base + suffix


def _extract_json(text: str) -> Any:
    candidate = text.strip()
    variants = [candidate]
    if candidate.startswith("```"):
        lines = candidate.splitlines()[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        variants.append("\n".join(lines).strip())
    for left, right in (("{", "}"), ("[", "]")):
        start, end = candidate.find(left), candidate.rfind(right)
        if start >= 0 and end > start:
            variants.append(candidate[start : end + 1])
    for value in variants:
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            continue
    raise ValueError("judge response did not contain parseable JSON")


@dataclass(frozen=True)
class JudgeEndpoint:
    protocol: str
    provider_id: str
    base_url: str
    api_key: str
    model: str
    fallback_used: bool
    same_provider_judge: bool
    same_model_judge_bias: bool


class JudgeTransportError(RuntimeError):
    def __init__(self, error_type: str, *, retryable: bool) -> None:
        super().__init__(error_type)
        self.error_type = error_type
        self.retryable = retryable


class AuditedDeepEvalJudge(DeepEvalBaseLLM):
    """DeepEval model that logs request identity and token evidence, never prompts."""

    def __init__(self, endpoint: JudgeEndpoint, *, timeout_seconds: float = 240) -> None:
        assert_offline_transport_allowed("DeepEval formal Judge transport")
        self.endpoint = endpoint
        self.adapter = endpoint.protocol
        self.provider_id = endpoint.provider_id
        self.model_name = endpoint.model
        self.name = endpoint.model
        self.model = self
        self._timeout = httpx.Timeout(connect=20, read=timeout_seconds, write=60, pool=20)
        self._client = httpx.Client(timeout=self._timeout)
        self._lock = Lock()
        self._context = local()
        self._calls: list[dict[str, Any]] = []
        self._responses: list[dict[str, Any]] = []

    def load_model(self, *args: Any, **kwargs: Any) -> "AuditedDeepEvalJudge":
        del args, kwargs
        return self

    def get_model_name(self, *args: Any, **kwargs: Any) -> str:
        del args, kwargs
        return self.model_name

    @property
    def call_records(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in self._calls]

    @property
    def response_records(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in self._responses]

    def set_evaluation_context(
        self,
        *,
        system_id: str,
        case_id: str,
        metric_id: str,
        repetition: int | None = None,
    ) -> None:
        self._context.value = {
            "system_id": system_id,
            "case_id": case_id,
            "metric_id": metric_id,
            "repetition": repetition,
        }

    def _request(self, prompt: str) -> tuple[str, dict[str, Any], str | None, str | None]:
        assert_offline_transport_allowed("DeepEval formal Judge transport")
        ep = self.endpoint
        if ep.protocol == "openai_chat_completions":
            url = _endpoint(ep.base_url, "/chat/completions")
            headers = {
                "Authorization": f"Bearer {ep.api_key}",
                "Content-Type": "application/json",
                # The paid runner is capped at two workers. Do not reuse a
                # Windows socket after a provider-side reset.
                "Connection": "close",
            }
            body = {
                "model": ep.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                "max_tokens": 1000,
                "store": False,
            }
        elif ep.protocol == "openai_responses":
            url = _endpoint(ep.base_url, "/responses")
            headers = {
                "Authorization": f"Bearer {ep.api_key}",
                "Content-Type": "application/json",
                "Connection": "close",
            }
            body = {
                "model": ep.model,
                "input": prompt,
                "temperature": 0,
                "max_output_tokens": 1000,
                "store": False,
            }
        elif ep.protocol == "anthropic_messages":
            url = _endpoint(ep.base_url, "/messages")
            headers = {
                "x-api-key": ep.api_key,
                "anthropic-version": os.environ.get(
                    "DEEPEVAL_JUDGE_ANTHROPIC_VERSION", "2023-06-01"
                ),
                "Content-Type": "application/json",
                "Connection": "close",
            }
            body = {
                "model": ep.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                "max_tokens": 1000,
            }
        else:  # pragma: no cover - selection prevents this.
            raise ValueError(f"unsupported judge protocol: {ep.protocol}")
        started = time.perf_counter()
        response: httpx.Response | None = None
        try:
            response = self._client.post(url, headers=headers, json=body)
            response.raise_for_status()
            payload = response.json()
        except httpx.TimeoutException as exc:
            raise JudgeTransportError("timeout", retryable=True) from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            kind = (
                "authentication_failure"
                if status in {401, 403}
                else "rate_limit"
                if status == 429
                else "provider_error"
            )
            raise JudgeTransportError(kind, retryable=status == 429 or status >= 500) from exc
        except (httpx.RequestError, OSError, json.JSONDecodeError) as exc:
            raise JudgeTransportError("connection_or_response_error", retryable=True) from exc
        latency_ms = round((time.perf_counter() - started) * 1000, 3)
        request_id = response.headers.get("x-request-id") or response.headers.get("request-id")
        actual_model = str(payload.get("model") or "") or None
        if ep.protocol == "openai_chat_completions":
            message = ((payload.get("choices") or [{}])[0].get("message") or {})
            content = message.get("content")
            if isinstance(content, list):
                content = "".join(str(x.get("text") or "") for x in content if isinstance(x, dict))
            usage_raw = payload.get("usage") or {}
            usage = {
                "input_tokens": int(usage_raw.get("prompt_tokens") or 0),
                "output_tokens": int(usage_raw.get("completion_tokens") or 0),
            }
        elif ep.protocol == "openai_responses":
            pieces: list[str] = []
            for item in payload.get("output") or []:
                for block in item.get("content") or [] if isinstance(item, dict) else []:
                    if isinstance(block, dict) and block.get("type") in {"output_text", "text"}:
                        pieces.append(str(block.get("text") or ""))
            content = payload.get("output_text") or "".join(pieces)
            usage_raw = payload.get("usage") or {}
            usage = {
                "input_tokens": int(usage_raw.get("input_tokens") or 0),
                "output_tokens": int(usage_raw.get("output_tokens") or 0),
            }
        else:
            content = "".join(
                str(item.get("text") or "")
                for item in payload.get("content") or []
                if isinstance(item, dict) and item.get("type") == "text"
            )
            usage_raw = payload.get("usage") or {}
            usage = {
                "input_tokens": int(usage_raw.get("input_tokens") or 0),
                "output_tokens": int(usage_raw.get("output_tokens") or 0),
            }
        if not isinstance(content, str) or not content.strip():
            raise JudgeTransportError("empty_response", retryable=False)
        usage["total_tokens"] = usage["input_tokens"] + usage["output_tokens"]
        call = {
            "timestamp": _now(),
            "protocol": ep.protocol,
            "provider_id": ep.provider_id,
            "configured_model": ep.model,
            "actual_response_model": actual_model,
            "model_identity_match": actual_model == ep.model,
            "request_id": request_id,
            "latency_ms": latency_ms,
            **usage,
            "status": "completed",
            **dict(getattr(self._context, "value", {}) or {}),
        }
        redacted_response = {
            "timestamp": call["timestamp"],
            "request_id": request_id,
            "actual_response_model": actual_model,
            "response_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "response_chars": len(content),
            "content_redacted": True,
        }
        with self._lock:
            call["call_index"] = len(self._calls) + 1
            self._calls.append(call)
            self._responses.append(redacted_response)
        return content, usage, request_id, actual_model

    def generate(self, prompt: str, schema: Any = None, **kwargs: Any) -> Any:
        del kwargs
        content, _, _, _ = self._request(prompt)
        if schema is None:
            return content
        payload = _extract_json(content)
        if hasattr(schema, "model_validate"):
            return schema.model_validate(payload)
        return schema(**payload)

    async def a_generate(self, prompt: str, schema: Any = None, **kwargs: Any) -> Any:
        # DeepEval is configured in synchronous mode for deterministic call accounting.
        return self.generate(prompt, schema=schema, **kwargs)


def _probe_once(
    *, protocol: str, provider_id: str, base_url: str, api_key: str, model: str,
    fallback_used: bool, same_provider: bool, same_model: bool, timeout_seconds: float,
) -> tuple[dict[str, Any], JudgeEndpoint]:
    endpoint = JudgeEndpoint(
        protocol=protocol,
        provider_id=provider_id,
        base_url=base_url,
        api_key=api_key,
        model=model,
        fallback_used=fallback_used,
        same_provider_judge=same_provider,
        same_model_judge_bias=same_model,
    )
    judge = AuditedDeepEvalJudge(endpoint, timeout_seconds=timeout_seconds)
    prompt = (
        'Return only JSON with exactly these keys: {"score": 0.73, '
        '"reason": "probe completed"}. The score must be a number from 0 to 1 '
        'and reason must be non-empty.'
    )
    content, usage, request_id, actual_model = judge._request(prompt)
    payload = _extract_json(content)
    score = payload.get("score") if isinstance(payload, dict) else None
    reason = payload.get("reason") if isinstance(payload, dict) else None
    record = {
        "protocol": protocol,
        "completed": True,
        "valid_score": isinstance(score, (int, float)) and not isinstance(score, bool) and 0 <= float(score) <= 1,
        "valid_reason": isinstance(reason, str) and bool(reason.strip()),
        "configured_model": model,
        "actual_response_model": actual_model,
        "model_identity_match": actual_model == model,
        "request_id": request_id,
        "latency_ms": (judge.call_records[-1].get("latency_ms") if judge.call_records else None),
        "input_tokens": int(usage.get("input_tokens") or 0),
        "output_tokens": int(usage.get("output_tokens") or 0),
        "total_tokens": int(usage.get("total_tokens") or 0),
        "paid_api": True,
    }
    return record, endpoint


def select_and_probe_judge(
    config: dict[str, Any],
    *,
    forced_identity: dict[str, Any] | None = None,
) -> tuple[JudgeEndpoint, list[dict[str, Any]]]:
    """Require three consecutive valid probes; fall back to generation endpoint.

    A resumed formal run supplies its already-probed identity so a transient
    endpoint becoming available cannot silently change the Judge mid-run.
    """

    judge_cfg = dict(config.get("judge") or {})
    generation = dict(config.get("generation") or {})
    timeout = float(judge_cfg.get("timeout_seconds", 240))
    candidates: list[tuple[str, str, str, str, str, bool, bool, bool]] = []
    jkey = os.environ.get(str(judge_cfg.get("api_key_env") or ""), "").strip()
    jbase = os.environ.get(str(judge_cfg.get("base_url_env") or ""), "").strip()
    jmodel = os.environ.get(str(judge_cfg.get("model_env") or ""), "").strip()
    if jkey and jbase and jmodel:
        for protocol in ("openai_chat_completions", "openai_responses", "anthropic_messages"):
            candidates.append((protocol, str(judge_cfg.get("provider_id") or "independent_judge"), jbase, jkey, jmodel, False, False, False))
    if judge_cfg.get("fallback_to_generation_endpoint", True):
        gkey = os.environ.get(str(generation.get("api_key_env") or ""), "").strip()
        gbase = os.environ.get(str(generation.get("base_url_env") or ""), "").strip()
        gmodel = str(generation.get("model") or os.environ.get("LLM_MODEL") or "").strip()
        if gkey and gbase and gmodel:
            candidates.append(("openai_chat_completions", str(generation.get("provider_id") or "generation_fallback"), gbase, gkey, gmodel, True, True, True))
    if forced_identity:
        forced_provider = str(forced_identity.get("provider_id") or "")
        forced_model = str(forced_identity.get("model") or "")
        forced_protocol = str(forced_identity.get("protocol") or "")
        candidates = [
            candidate
            for candidate in candidates
            if candidate[0] == forced_protocol
            and candidate[1] == forced_provider
            and candidate[4] == forced_model
        ]
        if not candidates:
            raise RuntimeError(
                "frozen Judge identity is unavailable; refusing to switch protocol or model on resume"
            )
    all_records: list[dict[str, Any]] = []
    for protocol, provider_id, base_url, api_key, model, fallback, same_provider, same_model in candidates:
        attempt_records: list[dict[str, Any]] = []
        selected: JudgeEndpoint | None = None
        try:
            for probe_index in range(1, 4):
                record, selected = _probe_once(
                    protocol=protocol, provider_id=provider_id, base_url=base_url,
                    api_key=api_key, model=model, fallback_used=fallback,
                    same_provider=same_provider, same_model=same_model,
                    timeout_seconds=timeout,
                )
                record["probe_index"] = probe_index
                attempt_records.append(record)
            all_records.extend(attempt_records)
            if selected and all(
                row["completed"] and row["valid_score"] and row["valid_reason"] and row["model_identity_match"]
                for row in attempt_records
            ):
                return selected, all_records
        except Exception as exc:  # Probe failure is recorded without response body or credentials.
            all_records.extend(attempt_records)
            all_records.append(
                {
                    "protocol": protocol,
                    "completed": False,
                    "valid_score": False,
                    "valid_reason": False,
                    "model_identity_match": False,
                    "error_type": type(exc).__name__,
                }
            )
    raise RuntimeError("no paid Judge endpoint completed three identity-valid probes")


__all__ = [
    "AuditedDeepEvalJudge",
    "JudgeEndpoint",
    "JudgeTransportError",
    "select_and_probe_judge",
]
