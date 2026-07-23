"""Full-system and causal re-execution for scenario runs."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.runner import (
    offline_llm_environment,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.methods.causal_ablations import (
    CAUSAL_ABLATION_METHODS,
    causal_method_config,
    causal_result_metadata,
    is_causal_method,
)
from fire_agent_demo.runtime.stages.decision.agent_brain.runtime import (
    resolve_agent_brain_mode,
)
from fire_agent_demo.runtime.pipeline import PipelineSupervisor, ScenarioRequest
from fire_agent_demo.runtime.pipeline.llm_usage import aggregate_llm_usage
from fire_agent_demo.control_planes.scenario_runner.inputs import safe_dict

SCENARIO_METHODS = ("full_system",) + tuple(
    mid
    for mid, cfg in CAUSAL_ABLATION_METHODS.items()
    if cfg.get("supported") and causal_result_metadata(mid).get("reexecution")
)


def sha256_json(payload: Any) -> str:
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def module_call_count(payload: dict[str, Any], module: str) -> int:
    behavior = safe_dict(payload.get("behavior"))
    if module == "rule_evidence_layer":
        return int(
            safe_dict(behavior.get("rule_matches") or payload.get("rule_matches")).get(
                "call_count"
            )
            or 0
        )
    if module == "knowledge_evidence_layer":
        return int(
            safe_dict(
                behavior.get("evidence_results") or payload.get("evidence_results")
            ).get("call_count")
            or 0
        )
    if module == "dynamic_state_layer":
        return int(
            safe_dict(
                behavior.get("tool_results") or payload.get("dynamic_state_results")
            ).get("call_count")
            or 0
        )
    if module == "risk_assessment":
        risk = safe_dict(
            payload.get("risk_assessment") or behavior.get("risk_assessment")
        )
        return int(risk.get("call_count") or 0)
    if module == "agent_brain":
        agent = safe_dict(payload.get("agent_output"))
        if agent.get("llm_status") == "ablated" or agent.get("mode") == "disabled":
            return 0
        return 1 if agent else 0
    if module == "safety_checker":
        safety = safe_dict(payload.get("safety_result"))
        if safety.get("status") == "unavailable":
            return 0
        return 1 if safety else 0
    if module == "hitl_gate":
        hitl = safe_dict(payload.get("hitl_result"))
        if hitl.get("hitl_status") == "unavailable":
            return 0
        return 1 if hitl else 0
    return 0


def run_pipeline_execution(
    *,
    scenario: str,
    method: str,
    agent_brain_mode: str | None,
    dynamic_state: dict[str, Any] | None,
    dynamic_source: str,
    gold_accessed: bool = False,
    resource_bundle: Any = None,
    runtime_config: Any = None,
    output_language: str = "zh-CN",
    media: list[dict[str, Any]] | None = None,
    vision_config: Any = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str]:
    """Execute one scenario; return payload, run_config extras, llm_flags, env_mode.

    Returns:
        (pipeline_payload, method_and_disable_meta, llm_flags, env_mode)
        where method_and_disable_meta includes disabled_modules, disable_verification,
        method_meta fields, and dynamic_state labeling helpers.
    """
    if method not in SCENARIO_METHODS:
        raise ValueError(
            "This canonical scenario runner supports full_system and true causal "
            "re-execution methods only. Use scripts/evaluation/fireagent_bench/"
            "compare_methods.py for diagnostic baselines."
        )
    if gold_accessed:
        raise RuntimeError("gold_accessed_during_online_execution must be false")

    disabled: set[str] = set()
    method_meta: dict[str, Any] = {"causal_claim": False, "reexecution": False}
    if is_causal_method(method):
        cfg = causal_method_config(method)
        method_meta = causal_result_metadata(method)
        if not (cfg.get("supported") and method_meta.get("reexecution")):
            raise ValueError(f"method not supported for true re-execution: {method}")
        disabled.add(str(cfg["disabled_module"]))

    requested_agent_brain_mode = agent_brain_mode
    agent_brain_mode, _ = resolve_agent_brain_mode(
        requested_agent_brain_mode,
        runtime_config=runtime_config,
    )
    env_mode = {
        "deterministic": "off",
        "llm_mock": "mock",
        "llm_api": "api",
    }.get(agent_brain_mode)
    if env_mode is None:
        raise ValueError(f"unsupported agent_brain_mode: {agent_brain_mode}")

    with offline_llm_environment(agent_brain_mode):
        payload = PipelineSupervisor().run(
            ScenarioRequest(
                scenario=scenario,
                media=media,
                vision_config=vision_config,
                agent_brain_mode=requested_agent_brain_mode,
                output_language=output_language,
                dynamic_state=dynamic_state,
                disabled_modules=disabled or None,
                resource_bundle=resource_bundle,
                runtime_config=runtime_config,
            )
        )
    if payload.get("supervisor_status") == "failed_closed":
        raise RuntimeError(
            f"Pipeline Supervisor failed closed: {payload.get('supervisor_error')}"
        )

    disable_verification = None
    if disabled:
        module = next(iter(disabled))
        observed = module_call_count(payload, module)
        disable_verification = {
            "module": module,
            "expected_call_count": 0,
            "observed_call_count": observed,
            "passed": observed == 0,
        }
        if not disable_verification["passed"]:
            raise RuntimeError(
                f"disable verification failed for {module}: call_count={observed}"
            )

    llm_flags = aggregate_llm_usage(payload, agent_brain_mode=agent_brain_mode)
    # Never mark simulated pipeline state as provided.
    if dynamic_source == "none" and str(
        payload.get("dynamic_state_source") or ""
    ) not in {
        "none",
        "",
    }:
        dyn_label = "simulated"
    else:
        dyn_label = dynamic_source

    resource_extras = _resource_runtime_run_config_extras(
        resource_bundle=resource_bundle,
        runtime_config=runtime_config,
    )

    exec_meta = {
        "disabled": disabled,
        "disable_verification": disable_verification,
        "method_meta": method_meta,
        "dyn_label": dyn_label,
        "dynamic_state": dynamic_state,
        "method": method,
        "agent_brain_mode": agent_brain_mode,
        "requested_agent_brain_mode": requested_agent_brain_mode,
        "output_language": output_language,
        "resource_runtime_extras": resource_extras,
    }
    return payload, exec_meta, llm_flags, env_mode


def _resource_runtime_run_config_extras(
    *,
    resource_bundle: Any,
    runtime_config: Any,
) -> dict[str, Any]:
    extras: dict[str, Any] = {}
    if resource_bundle is not None:
        config = getattr(resource_bundle, "config", None)
        manifest = safe_dict(getattr(resource_bundle, "manifest", None))
        extras["resource_bundle_id"] = getattr(
            config, "bundle_id", None
        ) or manifest.get("bundle_id")
        extras["resource_bundle_sha256"] = manifest.get("resource_bundle_sha256")
        rule_layer = safe_dict(manifest.get("rule_layer"))
        knowledge_layer = safe_dict(manifest.get("knowledge_layer"))
        extras["rule_corpus_sha256"] = rule_layer.get("corpus_sha256") or manifest.get(
            "rule_corpus_sha256"
        )
        extras["evidence_corpus_sha256"] = knowledge_layer.get(
            "corpus_sha256"
        ) or manifest.get("evidence_corpus_sha256")
        # Prefer dedicated triple fingerprint when present; else knowledge corpus.
        extras["kg_triples_sha256"] = (
            knowledge_layer.get("triple_corpus_sha256")
            or manifest.get("kg_triples_sha256")
            or knowledge_layer.get("corpus_sha256")
        )
        if getattr(config, "rule_layer", None) is not None:
            extras.setdefault("rule_top_k", int(config.rule_layer.top_k))
        if getattr(config, "knowledge_layer", None) is not None:
            extras.setdefault("evidence_top_k", int(config.knowledge_layer.top_k))
    if runtime_config is not None:
        extras["runtime_config_id"] = getattr(runtime_config, "config_id", None)
        try:
            from fire_agent_demo.shared.config import config_fingerprint

            extras["runtime_config_sha256"] = config_fingerprint(runtime_config)
        except Exception:  # noqa: BLE001
            extras["runtime_config_sha256"] = None
        retrieval = getattr(runtime_config, "retrieval", None)
        if retrieval is not None:
            extras["rule_top_k"] = int(getattr(retrieval, "rule_top_k", 5))
            extras["evidence_top_k"] = int(getattr(retrieval, "evidence_top_k", 5))
    return extras
