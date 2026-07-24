"""Deterministic control plane outside the FireAgent business pipeline."""

from __future__ import annotations

import time
import inspect
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from contextvars import copy_context
from typing import Any, Callable

from fire_agent_demo.runtime.stages.decision.agent_brain.runtime import (
    resolve_agent_brain_mode,
    validate_agent_brain_mode,
)
from fire_agent_demo.runtime.stages.input.validator import validate_raw_input
from fire_agent_demo.runtime.pipeline.execution_context import (
    ExecutionContext,
    ScenarioRequest,
)
from fire_agent_demo.runtime.contracts.invariants import (
    ALLOWED_LLM_CALLERS,
    LLMBoundaryViolation,
    capture_llm_calls,
    summarize_llm_calls,
)
from fire_agent_demo.runtime.contracts.stage_contracts import validate_stage_contracts
from fire_agent_demo.runtime.contracts.stage_registry import MODEL_BACKED_ONLINE_STAGES


PipelineCallable = Callable[..., dict[str, Any]]


class PipelineSupervisor:
    """Validate, invoke, monitor, and audit one canonical pipeline execution."""

    def __init__(self, pipeline_callable: PipelineCallable | None = None) -> None:
        if pipeline_callable is None:
            from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline

            pipeline_callable = run_full_pipeline
        self.pipeline_callable = pipeline_callable

    def create_execution_context(self, request: ScenarioRequest) -> ExecutionContext:
        context = ExecutionContext(request=request)
        if request.evaluated_at is not None:
            context.evaluated_at = request.evaluated_at
        context.record("execution_context_created", status="passed")
        return context

    def validate_request(self, context: ExecutionContext) -> None:
        validate_raw_input(context.request.scenario)
        if context.request.agent_brain_mode is not None:
            validate_agent_brain_mode(context.request.agent_brain_mode)
        if context.request.output_language not in {"zh-CN", "en"}:
            raise ValueError("output_language must be zh-CN or en")
        if context.request.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        context.record("request_validation", status="passed")

    def validate_configuration(self, context: ExecutionContext) -> None:
        runtime = context.request.runtime_config
        if runtime is None:
            raise ValueError("runtime_config is required by Pipeline Supervisor")
        execution = getattr(runtime, "execution", None)
        if execution is None:
            raise ValueError("runtime_config.execution is required")
        if getattr(execution, "real_world_execution_allowed", None) is not False:
            raise ValueError("real_world_execution_allowed must be false")
        if getattr(execution, "allow_persist", None) is not False:
            raise ValueError("allow_persist must be false")
        context.record("configuration_validation", status="passed")

    def validate_resources(self, context: ExecutionContext) -> None:
        bundle = context.request.resource_bundle
        if bundle is None:
            raise ValueError("resource_bundle is required by Pipeline Supervisor")
        manifest = getattr(bundle, "manifest", None)
        if not isinstance(manifest, dict) or not manifest:
            raise ValueError("resource_bundle manifest is missing")
        context.record("resource_readiness", status="passed")

    def enforce_llm_boundary(self, context: ExecutionContext) -> None:
        if ALLOWED_LLM_CALLERS != MODEL_BACKED_ONLINE_STAGES:
            raise LLMBoundaryViolation("single-LLM caller policy was modified")
        context.record("llm_boundary_preflight", status="passed")

    def invoke_pipeline(self, context: ExecutionContext) -> dict[str, Any]:
        request = context.request
        effective_mode, _ = resolve_agent_brain_mode(
            request.agent_brain_mode,
            runtime_config=request.runtime_config,
        )
        configured_timeouts = getattr(request.runtime_config, "stage_timeouts", None)
        if request.stage_timeout_seconds is not None:
            stage_timeouts = dict(request.stage_timeout_seconds)
        elif configured_timeouts is not None and hasattr(
            configured_timeouts, "to_dict"
        ):
            stage_timeouts = configured_timeouts.to_dict()
        else:
            stage_timeouts = {}
        kwargs: dict[str, Any] = {
            "agent_brain_mode": effective_mode,
            "output_language": request.output_language,
            "media": request.media,
            "vision_config": request.vision_config,
            "vision_adapter": request.vision_adapter,
            "tool_dynamic_state": request.dynamic_state,
            "disabled_modules": request.disabled_modules,
            "resource_bundle": request.resource_bundle,
            "runtime_config": request.runtime_config,
            "execution_context": context,
            "cancellation_token": context.cancellation_token,
            "stage_reporter": context.stage_reporter,
            "stage_timeout_seconds": stage_timeouts,
        }
        signature = inspect.signature(self.pipeline_callable)
        accepts_kwargs = any(
            parameter.kind is inspect.Parameter.VAR_KEYWORD
            for parameter in signature.parameters.values()
        )
        if not accepts_kwargs:
            kwargs = {
                key: value
                for key, value in kwargs.items()
                if key in signature.parameters
            }
        return self.pipeline_callable(request.scenario, **kwargs)

    def _invoke_with_timeout(self, context: ExecutionContext) -> dict[str, Any]:
        executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="fireagent-pipeline"
        )
        copied = copy_context()
        future = executor.submit(copied.run, self.invoke_pipeline, context)
        try:
            return future.result(timeout=context.request.timeout_seconds)
        except FutureTimeoutError as exc:
            reason = (
                f"pipeline exceeded cooperative timeout_seconds="
                f"{context.request.timeout_seconds}"
            )
            context.cancellation_token.cancel(reason)
            context.record("pipeline_cancellation", status="requested", detail=reason)
            cooperative_stop = False
            try:
                future.result(timeout=min(0.5, context.request.timeout_seconds))
                cooperative_stop = True
            except FutureTimeoutError:
                cooperative_stop = False
            except Exception:  # cancellation observed by the worker
                cooperative_stop = True
            context.record(
                "pipeline_cancellation_grace",
                status="stopped" if cooperative_stop else "grace_expired",
                detail="Python worker threads are not forcibly terminated.",
            )
            raise TimeoutError(reason) from exc
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

    @staticmethod
    def _fail_closed_result(
        context: ExecutionContext,
        *,
        error: BaseException,
        partial: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        result = dict(partial or {})
        result.update(
            {
                "stage": result.get("stage") or "pipeline_supervisor_failure_v1",
                "execution_id": context.execution_id,
                "supervisor_status": "failed_closed",
                "stage_contract_status": "failed",
                "degraded_mode": True,
                "audit_status": "complete_with_failure",
                "supervisor_error_type": type(error).__name__,
                "supervisor_error": str(error),
                "real_world_execution_allowed": False,
                "allow_persist": False,
                "deterministic_final_response": {
                    "stage": "deterministic_final_gate_v2",
                    "final_status": "blocked_by_pipeline_supervisor",
                    "final_response_allowed": False,
                    "real_world_execution_allowed": False,
                    "gate_reason": str(error),
                    "display_text": "Pipeline execution failed closed; no assistive actions were released.",
                    "citations": [],
                    "internal_briefing": result.get("composition_result", {}),
                    "user_visible_response": {
                        "display_text": "Pipeline execution failed closed; no assistive actions were released.",
                        "visible_actions": [],
                        "visible_blocked_actions": [],
                        "pending_confirmations": [],
                        "safety_notice": "Real-world execution is prohibited.",
                    },
                    "final_response": {
                        "display_text": "Pipeline execution failed closed; no assistive actions were released.",
                        "visible_actions": [],
                    },
                },
            }
        )
        return result

    def run(self, request: ScenarioRequest) -> dict[str, Any]:
        context = self.create_execution_context(request)
        result: dict[str, Any] | None = None
        boundary_summary: dict[str, Any] = {
            "llm_call_count": 0,
            "llm_callers": [],
            "llm_boundary_status": "passed",
            "llm_boundary_violations": [],
            "llm_call_trace": [],
        }
        contract_report: dict[str, Any] = {
            "status": "not_run",
            "errors": [],
            "validated_stages": [],
        }
        try:
            self.validate_request(context)
            self.validate_configuration(context)
            self.validate_resources(context)
            self.enforce_llm_boundary(context)
            with capture_llm_calls() as llm_trace:
                try:
                    result = self._invoke_with_timeout(context)
                finally:
                    boundary_summary = summarize_llm_calls(llm_trace)
            context.record("pipeline_invocation", status="passed")

            if boundary_summary["llm_boundary_status"] != "passed":
                raise LLMBoundaryViolation(
                    "runtime LLM trace contains a forbidden caller"
                )
            report = validate_stage_contracts(result)
            contract_report = report.to_dict()
            if report.status != "passed":
                raise ValueError(
                    "stage contract validation failed: " + "; ".join(report.errors)
                )
            context.record("stage_contract_validation", status="passed")

            final = result.get("deterministic_final_response")
            if (
                not isinstance(final, dict)
                or final.get("real_world_execution_allowed") is not False
            ):
                raise ValueError(
                    "final gate did not preserve the execution prohibition"
                )
            degraded = bool(
                isinstance(result.get("routing_plan"), dict)
                and result["routing_plan"].get("degraded_mode", {}).get("status")
                == "degraded"
            )
            status = "completed_degraded" if degraded else "completed"
            context.record("fail_closed_policy", status="passed")
            result.update(
                {
                    "execution_id": context.execution_id,
                    "supervisor_status": status,
                    "stage_contract_status": "passed",
                    "degraded_mode": degraded,
                    "audit_status": "complete",
                }
            )
        except Exception as exc:  # noqa: BLE001
            context.record(
                "failure_handling",
                status="failed_closed",
                detail=f"{type(exc).__name__}: {exc}",
            )
            result = self._fail_closed_result(context, error=exc, partial=result)

        elapsed_ms = round(
            (time.perf_counter() - context.started_at_monotonic) * 1000.0, 3
        )
        result.update(boundary_summary)
        effective_mode, mode_source = resolve_agent_brain_mode(
            request.agent_brain_mode,
            runtime_config=request.runtime_config,
        )
        result.update(
            {
                "requested_agent_brain_mode": request.agent_brain_mode,
                "effective_agent_brain_mode": effective_mode,
                "mode_source": mode_source,
            }
        )
        result["supervisor_record"] = {
            "execution_id": context.execution_id,
            "status": result.get("supervisor_status"),
            "request_validation": "passed"
            if any(
                event["event"] == "request_validation" for event in context.audit_events
            )
            else "failed",
            "configuration_validation": "passed"
            if any(
                event["event"] == "configuration_validation"
                for event in context.audit_events
            )
            else "failed",
            "resource_readiness": "passed"
            if any(
                event["event"] == "resource_readiness" for event in context.audit_events
            )
            else "failed",
            "stage_contracts": contract_report,
            "llm_boundary": boundary_summary,
            "timeout_seconds": request.timeout_seconds,
            "timeout_semantics": "cooperative_cancellation_with_grace_period",
            "cancellation_requested": context.cancellation_token.is_cancelled,
            "retry_policy": "no_pipeline_retry_agent_brain_falls_back_deterministically",
            "elapsed_ms": elapsed_ms,
            "stage_status": dict(context.stage_status),
            "stage_metadata": dict(context.stage_metadata),
            "audit_events": [dict(event) for event in context.audit_events],
            "provenance": result.get("provenance_manifest", {}),
        }
        result["evaluation_record"] = {
            "execution_id": context.execution_id,
            "supervisor_status": result.get("supervisor_status"),
            "stage_contract_status": result.get("stage_contract_status"),
            "llm_call_count": result.get("llm_call_count", 0),
            "llm_callers": result.get("llm_callers", []),
            "degraded_mode": result.get("degraded_mode", True),
            "audit_status": result.get("audit_status"),
            "real_world_execution_allowed": False,
        }
        return result


__all__ = ["PipelineSupervisor", "ScenarioRequest"]
