"""Persisted run-budget ledger for the internal evaluation plane."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[3]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    _text = str(_candidate)
    if _text not in sys.path:
        sys.path.insert(0, _text)

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping


@dataclass(slots=True)
class RunBudgetLedger:
    """Shared request/token budget across stages of one internal workflow."""

    workflow_request_budget: int = 20
    workflow_token_budget: int = 200000
    max_concurrency: int = 1
    requests_reserved: int = 0
    requests_sent: int = 0
    requests_completed: int = 0
    requests_failed: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    usage_missing_count: int = 0
    quota_stop_triggered: bool = False
    path: Path | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.workflow_request_budget < 1 or self.workflow_token_budget < 1:
            raise ValueError("budget limits must be positive")
        if self.max_concurrency != 1:
            raise ValueError("max_concurrency must remain 1")

    @classmethod
    def load_or_create(
        cls,
        path: str | Path,
        *,
        max_requests: int = 20,
        max_total_tokens: int = 200000,
        max_concurrency: int = 1,
    ) -> RunBudgetLedger:
        target = Path(path)
        if target.is_file():
            payload = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(payload, Mapping):
                raise ValueError("budget ledger must be a JSON object")
            ledger = cls.from_dict(payload)
            ledger.path = target
            return ledger
        ledger = cls(
            workflow_request_budget=max_requests,
            workflow_token_budget=max_total_tokens,
            max_concurrency=max_concurrency,
            path=target,
        )
        ledger.save()
        return ledger

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> RunBudgetLedger:
        return cls(
            workflow_request_budget=int(
                payload.get("workflow_request_budget")
                or payload.get("max_requests")
                or 20
            ),
            workflow_token_budget=int(
                payload.get("workflow_token_budget")
                or payload.get("max_total_tokens")
                or 200000
            ),
            max_concurrency=int(payload.get("max_concurrency") or 1),
            requests_reserved=int(payload.get("requests_reserved") or 0),
            requests_sent=int(payload.get("requests_sent") or 0),
            requests_completed=int(payload.get("requests_completed") or 0),
            requests_failed=int(payload.get("requests_failed") or 0),
            input_tokens=int(payload.get("input_tokens") or 0),
            output_tokens=int(payload.get("output_tokens") or 0),
            reasoning_tokens=int(
                payload.get("reasoning_tokens")
                or payload.get("reasoning_tokens_if_available")
                or 0
            ),
            usage_missing_count=int(payload.get("usage_missing_count") or 0),
            quota_stop_triggered=bool(payload.get("quota_stop_triggered") or False),
        )

    def remaining_requests(self) -> int:
        return max(self.workflow_request_budget - self.requests_sent, 0)

    def remaining_tokens(self) -> int:
        used = self.input_tokens + self.output_tokens
        return max(self.workflow_token_budget - used, 0)

    def stage_limits(self) -> tuple[int, int]:
        """Return (max_requests, max_total_tokens) for the next stage."""
        return self.remaining_requests(), max(self.remaining_tokens(), 1)

    def merge_stage(self, payload: Mapping[str, Any]) -> None:
        """Absorb a stage BudgetGuard / usage dict into the ledger."""
        self.requests_sent += int(payload.get("requests_sent") or 0)
        self.requests_completed += int(payload.get("requests_completed") or 0)
        self.requests_failed += int(payload.get("requests_failed") or 0)
        self.input_tokens += int(payload.get("input_tokens") or 0)
        self.output_tokens += int(payload.get("output_tokens") or 0)
        self.reasoning_tokens += int(
            payload.get("reasoning_tokens")
            or payload.get("reasoning_tokens_if_available")
            or 0
        )
        self.usage_missing_count += int(payload.get("usage_missing_count") or 0)
        if payload.get("quota_stop_triggered"):
            self.quota_stop_triggered = True
        if self.requests_sent >= self.workflow_request_budget:
            self.quota_stop_triggered = True
        if self.input_tokens + self.output_tokens >= self.workflow_token_budget:
            self.quota_stop_triggered = True
        self.save()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "run-budget-ledger-v1",
            "plane": "internal_system_evaluation",
            "workflow_request_budget": self.workflow_request_budget,
            "workflow_token_budget": self.workflow_token_budget,
            "max_concurrency": self.max_concurrency,
            "requests_reserved": self.requests_reserved,
            "requests_sent": self.requests_sent,
            "requests_completed": self.requests_completed,
            "requests_failed": self.requests_failed,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "usage_missing_count": self.usage_missing_count,
            "quota_stop_triggered": self.quota_stop_triggered,
            "remaining_requests": self.remaining_requests(),
            "remaining_tokens": self.remaining_tokens(),
        }

    def save(self) -> Path:
        if self.path is None:
            raise RuntimeError("budget ledger path is not set")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
        temporary.replace(self.path)
        return self.path


__all__ = ["RunBudgetLedger"]
