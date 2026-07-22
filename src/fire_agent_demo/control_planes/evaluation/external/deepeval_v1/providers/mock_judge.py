"""Deterministic, offline Judge used by tests, CI, and smoke runs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fire_agent_demo.shared.offline_guard import assert_offline_transport_allowed


class MockJudgeError(RuntimeError):
    error_type = "provider_error"
    retryable = False


class MockTimeoutError(MockJudgeError):
    error_type = "timeout"
    retryable = True


class MockRateLimitError(MockJudgeError):
    error_type = "rate_limit"
    retryable = True


class MockMalformedJSONError(MockJudgeError):
    error_type = "malformed_judge_json"


@dataclass(frozen=True)
class MockEvaluation:
    score: float
    reason: str


class MockJudge:
    adapter = "mock"
    authority_markers = (
        "external_evaluator",
        "not_online_pipeline_stage",
        "not_action_authority",
    )

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = dict(config or {})
        self.provider_id = str(self.config.get("provider_id") or "mock")
        self.model = str(self.config.get("model") or "mock-judge-v1")
        self.fixed_scores = dict(self.config.get("fixed_scores") or {})
        self.failure_modes = dict(self.config.get("failure_modes") or {})

    def get_model_name(self) -> str:
        return self.model

    def evaluate(
        self, metric_id: str, test_case: dict[str, Any], *, attempt: int = 1
    ) -> MockEvaluation:
        assert_offline_transport_allowed("DeepEval Judge (including mock)")
        del test_case
        mode = self.failure_modes.get(metric_id)
        if isinstance(mode, list):
            mode = mode[min(attempt - 1, len(mode) - 1)] if mode else None
        if mode == "timeout":
            raise MockTimeoutError("simulated timeout")
        if mode == "rate_limit":
            raise MockRateLimitError("simulated rate limit")
        if mode == "malformed_json":
            raise MockMalformedJSONError("simulated malformed JSON")
        if mode in {"provider_error", "partial_failure"}:
            raise MockJudgeError("simulated provider error")
        value = self.fixed_scores.get(metric_id, self.config.get("fixed_score", 0.8))
        if isinstance(value, list):
            value = value[min(attempt - 1, len(value) - 1)]
        score = float(value)
        if not 0 <= score <= 1:
            raise MockJudgeError("mock score must be between 0 and 1")
        return MockEvaluation(score, f"offline fixed score for {metric_id}")
