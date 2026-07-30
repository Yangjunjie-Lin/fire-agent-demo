"""Execution-context contracts owned by the outer Pipeline Supervisor."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from dataclasses import dataclass, field
from threading import Event
from typing import Any


class PipelineCancellationError(TimeoutError):
    """Raised when the cooperative pipeline cancellation token is set."""


@dataclass(slots=True)
class CancellationToken:
    _event: Event = field(default_factory=Event)
    reason: str = ""

    def cancel(self, reason: str) -> None:
        self.reason = str(reason)
        self._event.set()

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        if self.is_cancelled:
            raise PipelineCancellationError(self.reason or "pipeline cancelled")


@dataclass(slots=True)
class ScenarioRequest:
    scenario: str
    media: list[dict[str, Any]] | None = None
    vision_config: Any = None
    vision_adapter: Any = None
    agent_brain_mode: str | None = None
    output_language: str = "zh-CN"
    dynamic_state: dict[str, Any] | None = None
    disabled_modules: set[str] | None = None
    resource_bundle: Any = None
    runtime_config: Any = None
    timeout_seconds: float = 180.0
    stage_timeout_seconds: dict[str, float] | None = None
    evaluated_at: str | None = None


@dataclass(slots=True)
class ExecutionContext:
    request: ScenarioRequest
    execution_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    started_at_monotonic: float = field(default_factory=time.perf_counter)
    stage_status: dict[str, str] = field(default_factory=dict)
    audit_events: list[dict[str, Any]] = field(default_factory=list)
    degraded_reasons: list[str] = field(default_factory=list)
    stage_metadata: dict[str, dict[str, Any]] = field(default_factory=dict)
    cancellation_token: CancellationToken = field(default_factory=CancellationToken)
    evaluated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def record(self, event: str, *, status: str, detail: str = "") -> None:
        self.audit_events.append({"event": event, "status": status, "detail": detail})

    def mark_stage(
        self,
        stage: str,
        status: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.stage_status[stage] = status
        if metadata:
            self.stage_metadata[stage] = dict(metadata)
        self.record(
            f"stage:{stage}",
            status=status,
            detail=str(metadata or ""),
        )

    def stage_reporter(
        self,
        stage: str,
        status: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.mark_stage(stage, status, metadata)


__all__ = [
    "CancellationToken",
    "ExecutionContext",
    "PipelineCancellationError",
    "ScenarioRequest",
]
