"""Small serializable models used by the external evaluator."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class MetricDefinition:
    metric_id: str
    display_name: str
    origin: str
    evaluation_params: tuple[str, ...]
    criteria: str = ""
    evaluation_steps: tuple[str, ...] = ()


@dataclass
class MetricResult:
    metric_id: str
    display_name: str
    metric_origin: str
    score: float | None
    threshold: float
    passed: bool | None
    applicable: bool
    status: str
    reason: str
    repetitions: list[float] = field(default_factory=list)
    repetition_statistics: dict[str, Any] = field(default_factory=dict)
    judge_instability: bool = False
    rubric_sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class JudgeFailure:
    case_id: str
    system_name: str
    metric_id: str
    attempt: int
    error_type: str
    error_message: str
    retryable: bool
    timestamp: str
    repetition: int = 1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ImportReport:
    imported_count: int
    missing_case_ids: tuple[str, ...]
    extra_case_ids: tuple[str, ...]
    input_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
