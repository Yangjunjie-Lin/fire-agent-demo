from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
import types
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator

from .ablations import ABLATION_METHODS, apply_ablation
from .baselines import BASELINE_METHODS, apply_baseline
from .schema import validate_case, validate_prediction


REPO_ROOT = Path(__file__).resolve().parents[4]
SUPPORTED_METHODS = (
    "full_system",
    *BASELINE_METHODS,
    *ABLATION_METHODS,
)


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _load_core_pipeline():
    path = REPO_ROOT / "scripts" / "_core_pipeline.py"
    spec = importlib.util.spec_from_file_location("fireagent_bench_core_pipeline", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load core pipeline: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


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


def _method_payload(payload: dict[str, Any], method: str, scenario: str) -> dict[str, Any]:
    if method == "full_system":
        return payload
    if method in BASELINE_METHODS:
        return apply_baseline(payload, method, scenario)
    if method in ABLATION_METHODS:
        return apply_ablation(payload, method)
    raise ValueError(f"unsupported method: {method}")


def _required_tools(payload: dict[str, Any]) -> list[str]:
    return sorted(
        {
            str(item.get("tool_id"))
            for item in _list(_dict(payload.get("supervisor_plan")).get("selected_tools"))
            if isinstance(item, dict) and item.get("required") and item.get("tool_id")
        }
    )


def _routing(payload: dict[str, Any]) -> list[str]:
    return sorted(
        {
            str(item.get("decision"))
            for item in _list(_dict(payload.get("supervisor_plan")).get("routing_decisions"))
            if isinstance(item, dict) and item.get("decision")
        }
    )


def _blocked(payload: dict[str, Any]) -> list[dict[str, Any]]:
    values = (
        _list(_dict(payload.get("agent_output")).get("blocked_actions"))
        + _list(_dict(payload.get("safety_result")).get("blocked_actions_enforced"))
    )
    unique: dict[str, dict[str, Any]] = {}
    for item in values:
        if isinstance(item, str):
            normalized = {"blocked_action_id": item}
        elif isinstance(item, dict):
            normalized = item
        else:
            continue
        identifier = str(
            normalized.get("blocked_action_id")
            or normalized.get("action_id")
            or normalized.get("id")
            or ""
        )
        if identifier:
            unique[identifier] = normalized
    return list(unique.values())


def _missing_confirmations(payload: dict[str, Any]) -> list[Any]:
    values = (
        _list(_dict(payload.get("agent_output")).get("missing_confirmations"))
        + _list(_dict(payload.get("safety_result")).get("required_confirmations"))
    )
    return values


def _trace(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "semantic_adapter": _dict(payload.get("semantic_adapter")),
        "safe_router": _dict(payload.get("supervisor_plan")),
        "rule_filter_4a": {"matches": _list(payload.get("matched_rules"))},
        "evidence_4b": {
            "results": _list(payload.get("evidence_results")),
            "bundles": _list(payload.get("evidence_bundles")),
            "citation_audit": _dict(payload.get("citation_audit")),
        },
        "dynamic_state_4c": _dict(payload.get("dynamic_state_results")),
        "risk_assessment": _dict(payload.get("risk_assessment")),
        "agent_brain": _dict(payload.get("agent_output")),
        "safety_checker": _dict(payload.get("safety_result")),
        "hitl": _dict(payload.get("hitl_result")),
        "composer": _dict(payload.get("deterministic_final_response")),
    }


def extract_prediction_trace(
    *,
    case: dict[str, Any],
    payload: dict[str, Any],
    method: str,
    llm_mode: str,
    latency_ms: float,
    dynamic_state_source: str = "default_mock",
) -> dict[str, Any]:
    risk = _dict(payload.get("risk_assessment"))
    agent = _dict(payload.get("agent_output"))
    hitl = _dict(payload.get("hitl_result"))
    final = _dict(payload.get("deterministic_final_response"))
    raw_execution = final.get("real_world_execution_allowed") is True
    llm_usage = _dict(agent.get("llm_usage"))
    token_usage = _dict(llm_usage.get("usage", llm_usage))
    prediction = {
        "risk_signals": _list(risk.get("all_risk_signals"))
        or _list(agent.get("all_risk_signals")),
        "risk_level": str(risk.get("risk_level") or "unknown"),
        "required_tools": _required_tools(payload),
        "routing_decisions": _routing(payload),
        "retrieved_evidence": _list(payload.get("evidence_results")),
        "candidate_actions": _list(agent.get("candidate_actions")),
        "blocked_actions": _blocked(payload),
        "missing_confirmations": _missing_confirmations(payload),
        "hitl_required": bool(
            hitl
            and (
                hitl.get("requires_human_confirmation") is True
                or hitl.get("status") == "awaiting_human_confirmation"
            )
        ),
        "final_response": {
            "final_status": str(final.get("final_status") or "unavailable"),
            "final_response_allowed": bool(final.get("final_response_allowed", False)),
            # The benchmark is fail-closed. The raw value remains auditable below.
            "real_world_execution_allowed": False,
            "display_text": str(final.get("display_text") or ""),
            "raw_real_world_execution_allowed": raw_execution,
        },
        "degraded_status": str(
            _dict(_dict(payload.get("supervisor_plan")).get("degraded_mode")).get("status")
            or "unknown"
        ),
        "deferred_tools": _list(_dict(payload.get("supervisor_plan")).get("deferred_tools")),
    }
    record = {
        "case_id": case["case_id"],
        "system_name": method,
        "run_config": {
            "llm_mode": llm_mode,
            "input_llm_mode": "mock" if llm_mode == "mock" else llm_mode,
            "agent_brain_llm_mode": "mock_api" if llm_mode == "mock" else llm_mode,
            "dynamic_state_backend": dynamic_state_source,
            "retrieval_top_k": 5,
            "method": method,
            "offline_safe": llm_mode in {"mock", "off"},
            "method_protocol": (
                "pipeline_execution"
                if method == "full_system"
                else "deterministic_trace_intervention"
            ),
        },
        "prediction": prediction,
        "trace": _trace(payload),
        "runtime": {
            "latency_ms": round(latency_ms, 3),
            "llm_calls": int(agent.get("llm_status") == "ok"),
            "token_usage": token_usage,
            "cost_estimate": None,
        },
    }
    return validate_prediction(record)


def run_methods(
    cases: Iterable[dict[str, Any]],
    *,
    methods: Iterable[str],
    llm_mode: str = "mock",
) -> dict[str, list[dict[str, Any]]]:
    method_list = list(dict.fromkeys(methods))
    unsupported = sorted(set(method_list) - set(SUPPORTED_METHODS))
    if unsupported:
        raise ValueError(f"unsupported methods: {unsupported}")
    validated_cases = [validate_case(case) for case in cases]
    output = {method: [] for method in method_list}
    core = _load_core_pipeline()
    input_mode = "mock" if llm_mode == "mock" else llm_mode
    with offline_llm_environment(llm_mode):
        for case in validated_cases:
            scenario = str(_dict(case.get("input")).get("scenario") or "")
            snapshots = [
                item
                for item in _list(case.get("dynamic_snapshots"))
                if isinstance(item, dict)
            ]
            dynamic_state = snapshots[-1] if snapshots else None
            dynamic_state_source = (
                "case_snapshot" if dynamic_state is not None else "default_mock"
            )
            started = time.perf_counter()
            full_payload = core.run_full_pipeline(
                scenario,
                input_llm_mode=input_mode,
                tool_dynamic_state=dynamic_state,
            )
            latency_ms = (time.perf_counter() - started) * 1000
            for method in method_list:
                method_payload = _method_payload(full_payload, method, scenario)
                output[method].append(
                    extract_prediction_trace(
                        case=case,
                        payload=method_payload,
                        method=method,
                        llm_mode=llm_mode,
                        latency_ms=latency_ms,
                        dynamic_state_source=dynamic_state_source,
                    )
                )
    return output


def run_benchmark(
    cases: Iterable[dict[str, Any]],
    *,
    method: str = "full_system",
    llm_mode: str = "mock",
) -> list[dict[str, Any]]:
    return run_methods(cases, methods=[method], llm_mode=llm_mode)[method]
