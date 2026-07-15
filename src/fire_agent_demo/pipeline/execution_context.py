"""Execution-context contracts owned by the outer Pipeline Supervisor."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ScenarioRequest:
    scenario: str
    agent_brain_mode: str = "deterministic"
    output_language: str = "zh-CN"
    dynamic_state: dict[str, Any] | None = None
    disabled_modules: set[str] | None = None
    resource_bundle: Any = None
    runtime_config: Any = None
    timeout_seconds: float = 180.0


@dataclass(slots=True)
class ExecutionContext:
    request: ScenarioRequest
    execution_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    started_at_monotonic: float = field(default_factory=time.perf_counter)
    stage_status: dict[str, str] = field(default_factory=dict)
    audit_events: list[dict[str, Any]] = field(default_factory=list)
    degraded_reasons: list[str] = field(default_factory=list)

    def record(self, event: str, *, status: str, detail: str = "") -> None:
        self.audit_events.append(
            {"event": event, "status": status, "detail": detail}
        )

    def mark_stage(self, stage: str, status: str) -> None:
        self.stage_status[stage] = status

