"""Shared safety and artifact helpers for live-model evaluation scripts."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlsplit

import yaml


DEFAULT_OUTPUT_ROOT = Path("outputs/evaluation/external/deepeval")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def load_yaml(path: str | Path) -> dict[str, Any]:
    payload = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("configuration must be a YAML object")
    return payload


def normalize_base_url(value: str) -> str:
    parsed = urlsplit(str(value or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("base_url_invalid")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("base_url_contains_forbidden_components")
    return value.rstrip("/")


def endpoint_url(base_url: str, path: str) -> str:
    return f"{normalize_base_url(base_url)}/{path.lstrip('/')}"


def sha256_json(payload: Any) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: str | Path, payload: Any) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(target)


def paid_run_confirmed(
    explicit_confirmation: bool,
    environment: Mapping[str, str] | None = None,
) -> bool:
    env = os.environ if environment is None else environment
    configured = str(env.get("LIVE_API_CONFIRM_PAID_RUN", "")).strip().lower()
    return explicit_confirmation or configured in {"1", "true", "yes", "on"}


def require_paid_run_confirmation(
    explicit_confirmation: bool,
    environment: Mapping[str, str] | None = None,
) -> None:
    if not paid_run_confirmed(explicit_confirmation, environment):
        raise RuntimeError("paid_run_confirmation_required")


@dataclass(slots=True)
class BudgetGuard:
    max_requests: int = 20
    max_total_tokens: int = 200000
    max_concurrency: int = 1
    requests_planned: int = 0
    requests_sent: int = 0
    requests_completed: int = 0
    requests_failed: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens_if_available: int = 0
    cache_tokens_if_available: int = 0
    usage_missing_count: int = 0
    quota_stop_triggered: bool = False
    _pending_output_token_limit: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.max_requests < 1 or self.max_total_tokens < 1:
            raise ValueError("live API budget limits must be positive")
        if self.max_concurrency != 1:
            raise ValueError("live API max_concurrency must remain 1")

    def before_request(self, *, output_token_limit: int) -> None:
        if self.requests_sent >= self.max_requests:
            self.quota_stop_triggered = True
            raise RuntimeError("request_budget_exhausted")
        if self._pending_output_token_limit:
            raise RuntimeError("previous_request_not_settled")
        requested_output = int(output_token_limit)
        if requested_output < 1:
            raise ValueError("output_token_limit must be positive")
        accounted = self.input_tokens + self.output_tokens + requested_output
        if accounted > self.max_total_tokens:
            self.quota_stop_triggered = True
            raise RuntimeError("token_budget_exhausted")
        self._pending_output_token_limit = requested_output
        self.requests_sent += 1

    def completed(self, usage: Mapping[str, Any] | None) -> None:
        self.requests_completed += 1
        data = dict(usage or {})
        input_tokens = int(data.get("prompt_tokens") or data.get("input_tokens") or 0)
        output_tokens = int(data.get("completion_tokens") or data.get("output_tokens") or 0)
        total_tokens = int(data.get("total_tokens") or 0)
        if not input_tokens and not output_tokens and total_tokens:
            input_tokens = total_tokens
        if not output_tokens and not data:
            output_tokens = self._pending_output_token_limit
            self.usage_missing_count += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self._pending_output_token_limit = 0
        details = data.get("completion_tokens_details") or data.get("output_tokens_details") or {}
        if isinstance(details, Mapping):
            self.reasoning_tokens_if_available += int(details.get("reasoning_tokens") or 0)
        prompt_details = data.get("prompt_tokens_details") or data.get("input_tokens_details") or {}
        if isinstance(prompt_details, Mapping):
            self.cache_tokens_if_available += int(
                prompt_details.get("cached_tokens") or prompt_details.get("cache_read_input_tokens") or 0
            )

    def failed(self) -> None:
        self.requests_failed += 1
        if self._pending_output_token_limit:
            # Failed providers commonly omit usage. Conservatively reserve the
            # configured output allowance so a sequence of failures cannot
            # bypass the total-token budget.
            self.output_tokens += self._pending_output_token_limit
            self.usage_missing_count += 1
            self._pending_output_token_limit = 0

    def restore(self, payload: Mapping[str, Any]) -> None:
        """Restore settled accounting for a checkpointed single-thread run."""

        if self._pending_output_token_limit:
            raise RuntimeError("cannot restore budget with a pending request")
        for name in (
            "requests_sent",
            "requests_completed",
            "requests_failed",
            "input_tokens",
            "output_tokens",
            "reasoning_tokens_if_available",
            "cache_tokens_if_available",
            "usage_missing_count",
        ):
            value = int(payload.get(name) or 0)
            if value < 0:
                raise ValueError("checkpoint budget counters must be non-negative")
            setattr(self, name, value)
        self.quota_stop_triggered = (
            self.requests_sent >= self.max_requests
            or self.input_tokens + self.output_tokens >= self.max_total_tokens
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "requests_planned": self.requests_planned,
            "requests_sent": self.requests_sent,
            "requests_completed": self.requests_completed,
            "requests_failed": self.requests_failed,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "reasoning_tokens_if_available": self.reasoning_tokens_if_available,
            "cache_tokens_if_available": self.cache_tokens_if_available,
            "usage_missing_count": self.usage_missing_count,
            "provider_cost_reported": None,
            "estimated_cost": None,
            "quota_stop_triggered": self.quota_stop_triggered,
            "max_requests": self.max_requests,
            "max_total_tokens": self.max_total_tokens,
            "max_concurrency": self.max_concurrency,
        }


def public_error(error_type: str, *, status_code: int | None = None) -> str:
    if status_code is not None:
        return f"{error_type}: HTTP {status_code}"
    return error_type


__all__ = [
    "BudgetGuard",
    "DEFAULT_OUTPUT_ROOT",
    "endpoint_url",
    "load_yaml",
    "normalize_base_url",
    "paid_run_confirmed",
    "public_error",
    "require_paid_run_confirmation",
    "sha256_file",
    "sha256_json",
    "utc_now",
    "write_json",
]
