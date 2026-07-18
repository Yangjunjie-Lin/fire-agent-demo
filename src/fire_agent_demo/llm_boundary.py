"""Deprecated LLM-boundary import façade."""

from fire_agent_demo.compatibility import warn_deprecated_import

warn_deprecated_import(
    "fire_agent_demo.shared.llm_boundary",
    "fire_agent_demo.runtime.contracts.invariants",
)

from fire_agent_demo.runtime.contracts.invariants import (
    ALLOWED_LLM_CALLERS,
    LLMBoundaryViolation,
    assert_allowed_llm_caller,
    capture_llm_calls,
    record_llm_call,
    summarize_llm_calls,
)

__all__ = [
    "ALLOWED_LLM_CALLERS",
    "LLMBoundaryViolation",
    "assert_allowed_llm_caller",
    "capture_llm_calls",
    "record_llm_call",
    "summarize_llm_calls",
]
