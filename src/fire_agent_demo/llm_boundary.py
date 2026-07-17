"""Runtime enforcement and tracing for the single-LLM boundary."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator


ALLOWED_LLM_CALLERS = frozenset({"agent_brain"})


class LLMBoundaryViolation(RuntimeError):
    """Raised when a non-Agent-Brain caller attempts a model invocation."""


_TRACE: ContextVar[list[dict[str, Any]] | None] = ContextVar(
    "fireagent_llm_call_trace", default=None
)


def assert_allowed_llm_caller(caller: str) -> None:
    if caller not in ALLOWED_LLM_CALLERS:
        raise LLMBoundaryViolation(
            f"LLM caller {caller!r} is forbidden; allowed callers: agent_brain"
        )


def record_llm_call(
    *,
    caller: str,
    mode: str,
    adapter: str,
    provider_id: str,
    model: str | None,
) -> None:
    allowed = caller in ALLOWED_LLM_CALLERS
    trace = _TRACE.get()
    if trace is not None:
        trace.append(
            {
                "caller": caller,
                "mode": mode,
                "adapter": adapter,
                "provider_id": provider_id,
                "model": model,
                "allowed": allowed,
                "attempted": True,
            }
        )
    if not allowed:
        assert_allowed_llm_caller(caller)


@contextmanager
def capture_llm_calls() -> Iterator[list[dict[str, Any]]]:
    trace: list[dict[str, Any]] = []
    token = _TRACE.set(trace)
    try:
        yield trace
    finally:
        _TRACE.reset(token)


def summarize_llm_calls(trace: list[dict[str, Any]]) -> dict[str, Any]:
    callers = sorted(
        {str(item.get("caller")) for item in trace if item.get("caller")}
    )
    violations = sorted(
        {
            str(item.get("caller"))
            for item in trace
            if item.get("caller") and item.get("allowed") is False
        }
    )
    return {
        "llm_call_count": len(trace),
        "llm_callers": callers,
        "llm_boundary_status": "passed" if not violations else "violated",
        "llm_boundary_violations": violations,
        "llm_call_trace": [dict(item) for item in trace],
    }

