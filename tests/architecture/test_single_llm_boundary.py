from __future__ import annotations

from pathlib import Path

import pytest

from fire_agent_demo.runtime.contracts.architecture_boundary import scan_single_llm_boundary
from fire_agent_demo.runtime.contracts.invariants import (
    LLMBoundaryViolation,
    capture_llm_calls,
    record_llm_call,
    summarize_llm_calls,
)


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_repository_wide_ast_provider_boundary() -> None:
    findings = scan_single_llm_boundary(REPO_ROOT)
    assert findings == []


def test_forbidden_runtime_caller_is_recorded_before_rejection() -> None:
    with capture_llm_calls() as trace:
        with pytest.raises(LLMBoundaryViolation):
            record_llm_call(
                caller="composer",
                mode="llm_api",
                adapter="openai_compatible",
                provider_id="custom",
                model="test-model",
            )
    summary = summarize_llm_calls(trace)
    assert summary["llm_boundary_status"] == "violated"
    assert summary["llm_boundary_violations"] == ["composer"]
    assert trace == [
        {
            "caller": "composer",
            "mode": "llm_api",
            "adapter": "openai_compatible",
            "provider_id": "custom",
            "model": "test-model",
            "allowed": False,
            "attempted": True,
        }
    ]


def test_agent_brain_runtime_caller_is_accepted() -> None:
    with capture_llm_calls() as trace:
        record_llm_call(
            caller="agent_brain",
            mode="llm_mock",
            adapter="mock",
            provider_id="mock",
            model="test-model",
        )
    assert summarize_llm_calls(trace)["llm_boundary_status"] == "passed"
