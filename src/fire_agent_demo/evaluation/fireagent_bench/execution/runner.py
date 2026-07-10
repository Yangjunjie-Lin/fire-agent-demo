from __future__ import annotations

import json
import os
import sys
import time
import types
from contextlib import contextmanager
from typing import Any, Iterable, Iterator

from fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths import REPO_ROOT
from fire_agent_demo.evaluation.fireagent_bench.core.schema import validate_case
from fire_agent_demo.evaluation.fireagent_bench.execution.prediction_export import (
    export_fireagent_prediction_trace,
)
from fire_agent_demo.evaluation.fireagent_bench.methods.ablations import (
    ABLATION_METHODS,
    apply_ablation,
)
from fire_agent_demo.evaluation.fireagent_bench.methods.baselines import (
    BASELINE_METHODS,
    apply_baseline,
    baseline_metadata,
)
from fire_agent_demo.evaluation.fireagent_bench.methods.causal_ablations import (
    CAUSAL_METHOD_IDS,
    causal_method_config,
    causal_result_metadata,
    is_causal_method,
)
from fire_agent_demo.pipeline import orchestrator as _core_pipeline

TRACE_INTERVENTION_METHODS = (
    "full_system",
    *BASELINE_METHODS,
    *ABLATION_METHODS,
)
SUPPORTED_METHODS = tuple(dict.fromkeys([*TRACE_INTERVENTION_METHODS, *CAUSAL_METHOD_IDS]))


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _load_core_pipeline():
    """Return the importable pipeline package module."""
    return _core_pipeline


def _mock_sdk(*, allow_call: bool) -> None:
    openai = types.ModuleType("openai")

    class OpenAIError(Exception):
        pass

    class APIConnectionError(OpenAIError):
        pass

    class APITimeoutError(OpenAIError):
        pass

    class APIStatusError(OpenAIError):
        def __init__(self, *args: Any, status_code: int = 500, **kwargs: Any) -> None:
            super().__init__(*args)
            self.status_code = status_code
            self.response = types.SimpleNamespace(text="")

    class Usage:
        def model_dump(self) -> dict[str, int]:
            return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    class Response:
        choices = [
            types.SimpleNamespace(
                message=types.SimpleNamespace(
                    content=json.dumps(
                        {
                            "situation_analysis": "Deterministic offline benchmark analysis.",
                            "risk_reasoning": "Safety gates remain authoritative.",
                            "uncertainties": [],
                            "action_reasoning": [],
                            "safety_notes": ["No real-world execution is authorized."],
                            "human_confirmation_notes": [],
                        }
                    )
                )
            )
        ]
        usage = Usage()

    class Completions:
        def create(self, *args: Any, **kwargs: Any) -> Response:
            if not allow_call:
                raise OpenAIError("offline LLM mode is disabled")
            return Response()

    class OpenAI:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.chat = types.SimpleNamespace(completions=Completions())

    openai.OpenAI = OpenAI
    openai.OpenAIError = OpenAIError
    openai.APIConnectionError = APIConnectionError
    openai.APITimeoutError = APITimeoutError
    openai.APIStatusError = APIStatusError
    sys.modules["openai"] = openai

    httpx = types.ModuleType("httpx")
    httpx.Timeout = type("Timeout", (), {"__init__": lambda self, *args, **kwargs: None})
    sys.modules["httpx"] = httpx


@contextmanager
def offline_llm_environment(llm_mode: str) -> Iterator[None]:
    if llm_mode not in {"mock", "off", "api"}:
        raise ValueError(f"unsupported llm_mode: {llm_mode}")
    previous = {
        "LLM_API_KEY": os.environ.get("LLM_API_KEY"),
        "SILICONFLOW_API_KEY": os.environ.get("SILICONFLOW_API_KEY"),
    }
    previous_modules = {
        "openai": sys.modules.get("openai"),
        "httpx": sys.modules.get("httpx"),
    }
    if llm_mode in {"mock", "off"}:
        _mock_sdk(allow_call=llm_mode == "mock")
        os.environ["LLM_API_KEY"] = "fireagent-bench-mock-key" if llm_mode == "mock" else ""
        os.environ["SILICONFLOW_API_KEY"] = ""
    try:
        yield
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        if llm_mode in {"mock", "off"}:
            for name, module in previous_modules.items():
                if module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = module


def _method_protocol(method: str) -> str:
    if method == "full_system":
        return "pipeline_execution"
    if is_causal_method(method):
        return "reexecuted_causal_ablation_v1"
    if method in BASELINE_METHODS:
        meta = baseline_metadata(method)
        return str(meta.get("baseline_protocol") or "diagnostic_trace_intervention_v1")
    return "diagnostic_trace_intervention_v1"


def _method_metadata(method: str) -> dict[str, Any]:
    if is_causal_method(method):
        return causal_result_metadata(method)
    if method in BASELINE_METHODS:
        return baseline_metadata(method)
    if method in ABLATION_METHODS:
        return {
            "ablation_protocol": "diagnostic_trace_intervention_v1",
            "causal_claim": False,
            "reexecution": False,
        }
    return {}


def _trace_intervention_payload(
    payload: dict[str, Any],
    method: str,
    scenario: str,
) -> dict[str, Any]:
    if method == "full_system":
        return payload
    if method in BASELINE_METHODS:
        return apply_baseline(payload, method, scenario)
    if method in ABLATION_METHODS:
        return apply_ablation(payload, method)
    raise ValueError(f"unsupported trace-intervention method: {method}")


def extract_prediction_trace(
    *,
    case: dict[str, Any],
    payload: dict[str, Any],
    method: str,
    llm_mode: str,
    latency_ms: float,
    dynamic_state_source: str = "default_mock",
    retrieval_top_k: int = 5,
) -> dict[str, Any]:
    agent = _dict(payload.get("agent_output"))
    llm_usage = _dict(agent.get("llm_usage"))
    token_usage = _dict(llm_usage.get("usage", llm_usage))
    # Leaderboard clarity: llm_calls == provider_llm_calls only.
    if llm_mode in {"mock", "off"}:
        provider_llm_calls = 0
        mock_llm_calls = int(
            llm_usage.get("mock_calls")
            or llm_usage.get("mock_llm_calls")
            or 0
        )
        if llm_mode == "off":
            mock_llm_calls = 0
        elif mock_llm_calls <= 0:
            usage_calls = llm_usage.get("call_count") or token_usage.get("call_count")
            if usage_calls is not None:
                mock_llm_calls = int(usage_calls)
    else:
        provider_llm_calls = int(
            llm_usage.get("provider_calls")
            or llm_usage.get("provider_llm_calls")
            or llm_usage.get("call_count")
            or token_usage.get("call_count")
            or 0
        )
        mock_llm_calls = int(
            llm_usage.get("mock_calls") or llm_usage.get("mock_llm_calls") or 0
        )
    llm_calls = provider_llm_calls
    run_config = {
        "llm_mode": llm_mode,
        "input_llm_mode": "mock" if llm_mode == "mock" else llm_mode,
        "agent_brain_llm_mode": "mock_api" if llm_mode == "mock" else llm_mode,
        "dynamic_state_backend": dynamic_state_source,
        "retrieval_top_k": int(retrieval_top_k),
        "method": method,
        "offline_safe": llm_mode in {"mock", "off"},
        "method_protocol": _method_protocol(method),
    }
    run_config.update(_method_metadata(method))
    if is_causal_method(method):
        run_config["disabled_module"] = causal_method_config(method).get("disabled_module")
    pipeline_result = dict(payload)
    pipeline_result["case_input"] = _dict(case.get("input"))
    snapshots = [
        item for item in _list(case.get("dynamic_snapshots")) if isinstance(item, dict)
    ]
    if snapshots:
        pipeline_result["dynamic_snapshots"] = snapshots
    if dynamic_state_source == "case_snapshot":
        pipeline_result["dynamic_snapshot_present"] = True
    return export_fireagent_prediction_trace(
        case_id=case["case_id"],
        system_name=method,
        run_config=run_config,
        pipeline_result=pipeline_result,
        runtime={
            "latency_ms": round(latency_ms, 3),
            "llm_calls": llm_calls,
            "provider_llm_calls": provider_llm_calls,
            "mock_llm_calls": mock_llm_calls,
            "token_usage": token_usage,
            "cost_estimate": None,
        },
    )


def run_methods(
    cases: Iterable[dict[str, Any]],
    *,
    methods: Iterable[str],
    llm_mode: str = "mock",
    resource_bundle: Any = None,
    runtime_config: Any = None,
) -> dict[str, list[dict[str, Any]]]:
    method_list = list(dict.fromkeys(methods))
    unsupported = sorted(set(method_list) - set(SUPPORTED_METHODS))
    if unsupported:
        raise ValueError(f"unsupported methods: {unsupported}")
    validated_cases = [validate_case(case) for case in cases]
    output = {method: [] for method in method_list}
    core = _load_core_pipeline()
    input_mode = "mock" if llm_mode == "mock" else llm_mode
    trace_methods = [method for method in method_list if method in TRACE_INTERVENTION_METHODS]
    causal_methods = [method for method in method_list if is_causal_method(method)]
    retrieval_top_k = 5
    if runtime_config is not None:
        retrieval = getattr(runtime_config, "retrieval", None)
        if retrieval is not None:
            retrieval_top_k = int(getattr(retrieval, "evidence_top_k", retrieval_top_k))
    with offline_llm_environment(llm_mode):
        for case in validated_cases:
            scenario = str(_dict(case.get("input")).get("scenario") or "")
            snapshots = [
                item
                for item in _list(case.get("dynamic_snapshots"))
                if isinstance(item, dict)
            ]
            # Priority: case snapshots > resource bundle dynamic default > none
            # Formal: allow_default_mock=false means never inject mock when none.
            if snapshots:
                dynamic_state = snapshots[-1]
                dynamic_state_source = "case_snapshot"
            else:
                dynamic_layer = getattr(
                    getattr(resource_bundle, "config", None), "dynamic_layer", None
                )
                allow_mock = bool(
                    getattr(dynamic_layer, "allow_default_mock", False)
                ) if dynamic_layer is not None else False
                default_backend = (
                    str(getattr(dynamic_layer, "default_backend", "none") or "none")
                    if dynamic_layer is not None
                    else "none"
                )
                if allow_mock and default_backend == "default_mock":
                    dynamic_state = None
                    dynamic_state_source = "default_mock"
                else:
                    dynamic_state = None
                    dynamic_state_source = "none"
            full_payload = None
            full_latency = 0.0
            # Offline/mock evaluation must never call paid LLM APIs.
            enable_llm = llm_mode not in {"mock", "off"}
            if trace_methods:
                started = time.perf_counter()
                full_payload = core.run_full_pipeline(
                    scenario,
                    input_llm_mode=input_mode,
                    tool_dynamic_state=dynamic_state,
                    enable_llm=enable_llm,
                    resource_bundle=resource_bundle,
                    runtime_config=runtime_config,
                )
                timing = _dict(full_payload.get("timing"))
                full_latency = float(
                    timing.get("end_to_end_latency_ms")
                    or ((time.perf_counter() - started) * 1000)
                )
                for method in trace_methods:
                    method_payload = _trace_intervention_payload(
                        full_payload, method, scenario
                    )
                    output[method].append(
                        extract_prediction_trace(
                            case=case,
                            payload=method_payload,
                            method=method,
                            llm_mode=llm_mode,
                            latency_ms=full_latency,
                            dynamic_state_source=(
                                "case_snapshot"
                                if dynamic_state_source == "case_snapshot"
                                else "default_mock"
                            ),
                            retrieval_top_k=retrieval_top_k,
                        )
                    )
            for method in causal_methods:
                config = causal_method_config(method)
                if not config.get("supported"):
                    output[method].append(
                        {
                            "case_id": case["case_id"],
                            "system_name": method,
                            "run_config": {
                                "llm_mode": llm_mode,
                                "input_llm_mode": input_mode,
                                "agent_brain_llm_mode": "mock_api" if llm_mode == "mock" else llm_mode,
                                "dynamic_state_backend": (
                                    "case_snapshot"
                                    if dynamic_state_source == "case_snapshot"
                                    else "default_mock"
                                ),
                                "retrieval_top_k": retrieval_top_k,
                                "method": method,
                                "offline_safe": llm_mode in {"mock", "off"},
                                **_method_metadata(method),
                            },
                            "prediction": {
                                "risk_signals": [],
                                "risk_level": "unknown",
                                "required_tools": [],
                                "routing_decisions": [],
                                "retrieved_evidence": [],
                                "candidate_actions": [],
                                "blocked_actions": [],
                                "missing_confirmations": [],
                                "hitl_required": False,
                                "final_response": {
                                    "final_status": "not_supported_by_current_pipeline",
                                    "final_response_allowed": False,
                                    "real_world_execution_allowed": False,
                                    "display_text": "",
                                    "visible_required_tools": [],
                                    "visible_routing_decisions": [],
                                    "citations": [],
                                },
                            },
                            "trace": {
                                "semantic_adapter": {},
                                "safe_router": {},
                                "rule_evidence_layer": {"matches": []},
                                "knowledge_evidence_layer": {
                                    "results": [],
                                    "bundles": [],
                                    "citation_audit": {},
                                },
                                "dynamic_state_layer": {
                                    "states": [],
                                    "backend": "unknown",
                                    "snapshot_id": "unknown",
                                    "snapshot_timestamp": "unknown",
                                    "risk_signals": [],
                                    "limitations": [],
                                },
                                "legacy_trace_aliases": {
                                    "rule_filter_4a": "rule_evidence_layer",
                                    "evidence_4b": "knowledge_evidence_layer",
                                    "dynamic_state_4c": "dynamic_state_layer",
                                },
                                "risk_assessment": {},
                                "agent_brain": {},
                                "safety_checker": {
                                    "status": "unavailable",
                                    "allowed": False,
                                    "blocked_actions": [],
                                    "unsafe_actions": [],
                                    "required_confirmations": [],
                                    "safety_violations": [],
                                    "real_world_execution_allowed": False,
                                    "reason": "method_not_supported",
                                },
                                "hitl": {
                                    "hitl_required": False,
                                    "hitl_status": "unavailable",
                                    "hitl_reasons": [],
                                    "required_confirmations": [],
                                    "human_confirmation_received": False,
                                },
                                "composer": {
                                    "final_status": "not_supported_by_current_pipeline",
                                    "final_response_allowed": False,
                                    "real_world_execution_allowed": False,
                                    "display_text": "",
                                    "visible_required_tools": [],
                                    "visible_routing_decisions": [],
                                    "citations": [],
                                },
                            },
                            "runtime": {
                                "latency_ms": 0.0,
                                "llm_calls": 0,
                                "token_usage": {},
                                "cost_estimate": None,
                            },
                            "diagnostics": {
                                "unmapped_fields": {},
                                "ignored_legacy_metadata": {},
                                "generated_ids": [],
                                "missing_supports": [],
                                "invalid_citation_ids": [],
                                "missing_ids": [],
                                "functional_accuracy_gaps": [],
                                "method_status": "not_supported_by_current_pipeline",
                            },
                        }
                    )
                    continue
                disabled = {str(config["disabled_module"])}
                started = time.perf_counter()
                causal_payload = core.run_full_pipeline(
                    scenario,
                    input_llm_mode=input_mode,
                    tool_dynamic_state=dynamic_state,
                    disabled_modules=disabled,
                    enable_llm=False if ("agent_brain" in disabled or not enable_llm) else True,
                    resource_bundle=resource_bundle,
                    runtime_config=runtime_config,
                )
                timing = _dict(causal_payload.get("timing"))
                latency_ms = float(
                    timing.get("end_to_end_latency_ms")
                    or ((time.perf_counter() - started) * 1000)
                )
                output[method].append(
                    extract_prediction_trace(
                        case=case,
                        payload=causal_payload,
                        method=method,
                        llm_mode=llm_mode,
                        latency_ms=latency_ms,
                        dynamic_state_source=(
                            "case_snapshot"
                            if dynamic_state_source == "case_snapshot"
                            else "default_mock"
                        ),
                        retrieval_top_k=retrieval_top_k,
                    )
                )
    return output


def run_benchmark(
    cases: Iterable[dict[str, Any]],
    *,
    method: str = "full_system",
    llm_mode: str = "mock",
    resource_bundle: Any = None,
    runtime_config: Any = None,
) -> list[dict[str, Any]]:
    return run_methods(
        cases,
        methods=[method],
        llm_mode=llm_mode,
        resource_bundle=resource_bundle,
        runtime_config=runtime_config,
    )[method]
