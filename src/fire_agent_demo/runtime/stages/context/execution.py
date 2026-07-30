"""Route-first module execution controller.

SAFE-Router produces an executable plan before Normative Rule / Knowledge-Evidence / Operational State run. Selected modules
are invoked only when required (or explicitly enabled). Skipped modules keep
call_count=0 and do not leak default mock state into Agent Brain.
"""

from __future__ import annotations

import time
from typing import Any, Callable

from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import (
    retrieve_evidence,
)
from fire_agent_demo.runtime.stages.context.evidence.knowledge.rule_matcher import (
    match_rules,
)
from fire_agent_demo.runtime.stages.context.tools.tool_runner import run_tools

TOOL_TO_LAYER = {
    "4A_rule_filter": "rule_evidence_layer",
    "4B_evidence_grounding": "knowledge_evidence_layer",
    "4C_dynamic_state_tools": "dynamic_state_layer",
}

LAYER_TO_TOOL = {value: key for key, value in TOOL_TO_LAYER.items()}

EMPTY_RULE_PAYLOAD = {
    "matches": [],
    "call_count": 0,
    "status": "skipped",
    "skip_reason": "not_selected_by_safe_router",
}

EMPTY_EVIDENCE_PAYLOAD = {
    "matches": [],
    "call_count": 0,
    "status": "skipped",
    "skip_reason": "not_selected_by_safe_router",
}

EMPTY_TOOL_PAYLOAD = {
    "tool_results": {},
    "dynamic_risk_signals": [],
    "stale_data_warnings": [],
    "requires_human_confirmation": False,
    "call_count": 0,
    "status": "skipped",
    "skip_reason": "not_selected_by_safe_router",
    "state_source": "none",
    "dynamic_state_backend": "none",
}


def _safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _tool_required(selected_tools: list[Any], tool_id: str) -> bool:
    for item in selected_tools:
        if isinstance(item, dict) and item.get("tool_id") == tool_id:
            return bool(item.get("required"))
        required = getattr(item, "required", None)
        tid = getattr(item, "tool_id", None)
        if tid == tool_id:
            return bool(required)
    return False


def selected_layer_plan(
    routing_plan: dict[str, Any],
    *,
    disabled_modules: set[str] | None = None,
    force_dynamic_from_case_snapshot: bool = False,
) -> dict[str, Any]:
    """Resolve which evidence layers should execute."""
    disabled = set(disabled_modules or ())
    selected_tools = _safe_list(routing_plan.get("selected_tools"))
    router_requested = {
        "rule_evidence_layer": _tool_required(selected_tools, "4A_rule_filter"),
        "knowledge_evidence_layer": _tool_required(
            selected_tools, "4B_evidence_grounding"
        ),
        "dynamic_state_layer": _tool_required(selected_tools, "4C_dynamic_state_tools"),
    }
    if _tool_required(selected_tools, "VISUAL_OBSERVATION"):
        router_requested["visual_observation"] = True
    # Explicit benchmark/case snapshots are themselves a request to inspect state.
    requested = dict(router_requested)
    if force_dynamic_from_case_snapshot:
        requested["dynamic_state_layer"] = True
    selected = {
        layer: bool(requested[layer]) and layer not in disabled for layer in requested
    }
    skip_reasons: dict[str, str] = {}
    for layer, want in requested.items():
        if layer in disabled:
            skip_reasons[layer] = "disabled_by_causal_ablation"
        elif not want:
            skip_reasons[layer] = "not_selected_by_safe_router"
    return {
        "router_requested": router_requested,
        "requested": requested,
        "selected": selected,
        "disabled": sorted(disabled),
        "skip_reasons": skip_reasons,
        "force_dynamic_from_case_snapshot": force_dynamic_from_case_snapshot,
    }


def _trace_entry(
    *,
    module_id: str,
    requested: bool,
    selected: bool,
    executed: bool,
    call_count: int,
    latency_ms: float,
    skip_reason: str | None,
    input_provenance: list[str],
    output_provenance: list[str],
) -> dict[str, Any]:
    return {
        "module_id": module_id,
        "requested": requested,
        "selected": selected,
        "actually_executed": executed,
        "call_count": call_count,
        "latency_ms": round(latency_ms, 3),
        "skip_reason": skip_reason,
        "input_provenance": input_provenance,
        "output_provenance": output_provenance,
    }


def _resolve_retrieval_top_k(
    *,
    resource_bundle: Any,
    runtime_config: Any,
    rule_top_k: int,
    evidence_top_k: int,
) -> tuple[int, int]:
    """Prefer runtime_config.retrieval, else bundle layer top_k, else kwargs."""
    resolved_rule = rule_top_k
    resolved_evidence = evidence_top_k
    if runtime_config is not None:
        retrieval = getattr(runtime_config, "retrieval", None)
        if retrieval is not None:
            resolved_rule = int(getattr(retrieval, "rule_top_k", resolved_rule))
            resolved_evidence = int(
                getattr(retrieval, "evidence_top_k", resolved_evidence)
            )
            return resolved_rule, resolved_evidence
    if resource_bundle is not None:
        config = getattr(resource_bundle, "config", None)
        if config is not None:
            rule_layer = getattr(config, "rule_layer", None)
            knowledge_layer = getattr(config, "knowledge_layer", None)
            if (
                rule_layer is not None
                and getattr(rule_layer, "top_k", None) is not None
            ):
                resolved_rule = int(rule_layer.top_k)
            if (
                knowledge_layer is not None
                and getattr(knowledge_layer, "top_k", None) is not None
            ):
                resolved_evidence = int(knowledge_layer.top_k)
    return resolved_rule, resolved_evidence


def _resolve_dynamic_backend(
    *,
    tool_dynamic_state: dict[str, Any] | None,
    tool_dynamic_state_backend: str,
    resource_bundle: Any,
) -> str:
    """When no explicit state is provided, honor bundle allow_default_mock policy."""
    if tool_dynamic_state is not None:
        return "in_memory"
    if resource_bundle is None:
        return tool_dynamic_state_backend
    dynamic_layer = getattr(
        getattr(resource_bundle, "config", None), "dynamic_layer", None
    )
    if dynamic_layer is None:
        return tool_dynamic_state_backend
    allow_mock = bool(getattr(dynamic_layer, "allow_default_mock", False))
    default_backend = str(getattr(dynamic_layer, "default_backend", "none") or "none")
    if allow_mock and default_backend == "default_mock":
        return "mock"
    # Formal: allow_default_mock=false means never inject mock when none.
    if not allow_mock or default_backend == "none":
        return "none"
    return tool_dynamic_state_backend


def execute_selected_modules(
    incident_shell: dict[str, Any],
    routing_plan: dict[str, Any],
    *,
    disabled_modules: set[str] | None = None,
    rule_dir: Any = None,
    rule_top_k: int = 5,
    evidence_dir: Any = None,
    evidence_top_k: int = 5,
    tool_state_dir: Any = None,
    tool_dynamic_state: dict[str, Any] | None = None,
    tool_dynamic_state_backend: str = "mock",
    tool_dynamic_state_db_path: Any = None,
    resource_bundle: Any = None,
    runtime_config: Any = None,
    rule_fn: Callable[..., dict[str, Any]] | None = None,
    evidence_fn: Callable[..., dict[str, Any]] | None = None,
    tools_fn: Callable[..., dict[str, Any]] | None = None,
    vision_fn: Callable[..., dict[str, Any]] | None = None,
    media: list[dict[str, Any]] | None = None,
    vision_config: Any = None,
    vision_adapter: Any = None,
    vision_project_root: Any = None,
    feature_switches: set[str] | None = None,
) -> dict[str, Any]:
    """Execute only SAFE-Router-selected layers and return updated behavior + trace.

    When ``resource_bundle`` is omitted, modules load corpora from directories
    (current default behavior). When provided, preloaded records/chunks/triples
    are injected and top_k comes from ``runtime_config.retrieval`` or bundle layers.
    """
    shell = dict(incident_shell)
    switches = set(feature_switches or ())
    structured = _safe_dict(shell.get("structured_incident"))
    plan = selected_layer_plan(
        routing_plan,
        disabled_modules=disabled_modules,
        force_dynamic_from_case_snapshot=tool_dynamic_state is not None,
    )
    requested = plan["requested"]
    selected = plan["selected"]
    skip_reasons = plan["skip_reasons"]
    router_requested = plan["router_requested"]
    force_dynamic = bool(plan["force_dynamic_from_case_snapshot"])
    resolved_rule_top_k, resolved_evidence_top_k = _resolve_retrieval_top_k(
        resource_bundle=resource_bundle,
        runtime_config=runtime_config,
        rule_top_k=rule_top_k,
        evidence_top_k=evidence_top_k,
    )
    retrieval_cfg = (
        getattr(runtime_config, "retrieval", None) if runtime_config else None
    )

    def _dynamic_provenance(entry: dict[str, Any]) -> dict[str, Any]:
        """Annotate dynamic-state selection when case snapshots force execution."""
        if not force_dynamic:
            return entry
        entry = dict(entry)
        entry.update(
            {
                "selection_source": "forced_by_case_snapshot",
                "router_selected": bool(router_requested.get("dynamic_state_layer")),
                "execution_selected": bool(selected.get("dynamic_state_layer")),
                "forced_by_track_policy": True,
            }
        )
        return entry

    rule_impl = rule_fn or match_rules
    evidence_impl = evidence_fn or retrieve_evidence
    tools_impl = tools_fn or run_tools

    execution_trace: list[dict[str, Any]] = []
    provenance_manifest: dict[str, Any] = {
        "schema": "agent_brain_input_provenance_v1",
        "layers": {},
        "real_world_execution_allowed": False,
    }

    # --- Rule layer ---
    if selected["rule_evidence_layer"]:
        started = time.perf_counter()
        rule_kwargs: dict[str, Any] = {"top_k": resolved_rule_top_k}
        if resource_bundle is not None:
            rule_kwargs["records"] = list(
                getattr(resource_bundle, "rule_records", []) or []
            )
        elif rule_dir is not None:
            rule_kwargs["rule_dir"] = rule_dir
        if rule_fn is None:
            rule_kwargs["feature_switches"] = switches
        rule_matches = rule_impl(structured, **rule_kwargs)
        latency = (time.perf_counter() - started) * 1000.0
        if not isinstance(rule_matches, dict):
            rule_matches = {"matches": [], "raw": rule_matches}
        rule_matches = dict(rule_matches)
        rule_matches["call_count"] = int(rule_matches.get("call_count") or 1)
        rule_matches["status"] = "executed"
        rule_matches.pop("skip_reason", None)
        output_ids = [
            str(item.get("rule_id") or item.get("id") or f"rule_{idx}")
            for idx, item in enumerate(_safe_list(rule_matches.get("matches")))
            if isinstance(item, dict)
        ]
        execution_trace.append(
            _trace_entry(
                module_id="rule_evidence_layer",
                requested=True,
                selected=True,
                executed=True,
                call_count=rule_matches["call_count"],
                latency_ms=latency,
                skip_reason=None,
                input_provenance=["structured_incident"],
                output_provenance=output_ids,
            )
        )
        provenance_manifest["layers"]["rule_evidence_layer"] = {
            "status": "executed",
            "asset_ids": output_ids,
            "call_count": rule_matches["call_count"],
        }
    else:
        reason = skip_reasons.get("rule_evidence_layer", "not_selected_by_safe_router")
        rule_matches = dict(EMPTY_RULE_PAYLOAD)
        rule_matches["skip_reason"] = reason
        if requested["rule_evidence_layer"]:
            rule_matches["status"] = "disabled_fail_closed"
            rule_matches["fail_closed"] = True
        execution_trace.append(
            _trace_entry(
                module_id="rule_evidence_layer",
                requested=requested["rule_evidence_layer"],
                selected=False,
                executed=False,
                call_count=0,
                latency_ms=0.0,
                skip_reason=reason,
                input_provenance=[],
                output_provenance=[],
            )
        )
        provenance_manifest["layers"]["rule_evidence_layer"] = {
            "status": "skipped",
            "asset_ids": [],
            "call_count": 0,
            "skip_reason": reason,
        }

    # --- Knowledge evidence layer ---
    if selected["knowledge_evidence_layer"]:
        started = time.perf_counter()
        evidence_kwargs: dict[str, Any] = {"top_k": resolved_evidence_top_k}
        if resource_bundle is not None:
            evidence_kwargs["chunks"] = list(
                getattr(resource_bundle, "evidence_chunks", []) or []
            )
            evidence_kwargs["triples"] = list(
                getattr(resource_bundle, "kg_triples", []) or []
            )
            if retrieval_cfg is not None:
                evidence_kwargs["retrieval_config"] = retrieval_cfg
        elif evidence_dir is not None:
            evidence_kwargs["evidence_dir"] = evidence_dir
            if retrieval_cfg is not None:
                evidence_kwargs["retrieval_config"] = retrieval_cfg
        elif retrieval_cfg is not None:
            evidence_kwargs["retrieval_config"] = retrieval_cfg
        if evidence_fn is None:
            evidence_kwargs["feature_switches"] = switches
        evidence_results = evidence_impl(structured, **evidence_kwargs)
        latency = (time.perf_counter() - started) * 1000.0
        if not isinstance(evidence_results, dict):
            evidence_results = {"matches": [], "raw": evidence_results}
        evidence_results = dict(evidence_results)
        evidence_results["call_count"] = int(evidence_results.get("call_count") or 1)
        evidence_results["status"] = "executed"
        evidence_results.pop("skip_reason", None)
        output_ids = [
            str(
                item.get("chunk_id")
                or item.get("evidence_id")
                or item.get("id")
                or f"ev_{idx}"
            )
            for idx, item in enumerate(_safe_list(evidence_results.get("matches")))
            if isinstance(item, dict)
        ]
        execution_trace.append(
            _trace_entry(
                module_id="knowledge_evidence_layer",
                requested=True,
                selected=True,
                executed=True,
                call_count=evidence_results["call_count"],
                latency_ms=latency,
                skip_reason=None,
                input_provenance=["structured_incident", "rule_signal_profile"],
                output_provenance=output_ids,
            )
        )
        provenance_manifest["layers"]["knowledge_evidence_layer"] = {
            "status": "executed",
            "asset_ids": output_ids,
            "call_count": evidence_results["call_count"],
        }
    else:
        reason = skip_reasons.get(
            "knowledge_evidence_layer", "not_selected_by_safe_router"
        )
        evidence_results = dict(EMPTY_EVIDENCE_PAYLOAD)
        evidence_results["skip_reason"] = reason
        if requested["knowledge_evidence_layer"]:
            evidence_results["status"] = "disabled_fail_closed"
            evidence_results["fail_closed"] = True
        execution_trace.append(
            _trace_entry(
                module_id="knowledge_evidence_layer",
                requested=requested["knowledge_evidence_layer"],
                selected=False,
                executed=False,
                call_count=0,
                latency_ms=0.0,
                skip_reason=reason,
                input_provenance=[],
                output_provenance=[],
            )
        )
        provenance_manifest["layers"]["knowledge_evidence_layer"] = {
            "status": "skipped",
            "asset_ids": [],
            "call_count": 0,
            "skip_reason": reason,
        }

    # --- Dynamic state layer ---
    if selected["dynamic_state_layer"]:
        started = time.perf_counter()
        # Explicit case snapshots use in-memory backend; never invent default mock
        # when the layer was not selected/disabled.
        backend = _resolve_dynamic_backend(
            tool_dynamic_state=tool_dynamic_state,
            tool_dynamic_state_backend=tool_dynamic_state_backend,
            resource_bundle=resource_bundle,
        )
        tool_kwargs: dict[str, Any] = {
            "dynamic_state_backend": backend,
        }
        if tool_state_dir is not None:
            tool_kwargs["state_dir"] = tool_state_dir
        if tool_dynamic_state is not None:
            tool_kwargs["dynamic_state"] = tool_dynamic_state
        if tool_dynamic_state_db_path is not None:
            tool_kwargs["dynamic_state_db_path"] = tool_dynamic_state_db_path
        if tools_fn is None:
            tool_kwargs["feature_switches"] = switches
        tool_results = tools_impl(structured, **tool_kwargs)
        latency = (time.perf_counter() - started) * 1000.0
        if not isinstance(tool_results, dict):
            tool_results = {"tool_results": {}, "raw": tool_results}
        tool_results = dict(tool_results)
        tool_results["call_count"] = int(tool_results.get("call_count") or 1)
        tool_results["status"] = "executed"
        tool_results.pop("skip_reason", None)
        output_ids = sorted(
            str(key) for key in _safe_dict(tool_results.get("tool_results"))
        )
        execution_trace.append(
            _dynamic_provenance(
                _trace_entry(
                    module_id="dynamic_state_layer",
                    requested=True,
                    selected=True,
                    executed=True,
                    call_count=tool_results["call_count"],
                    latency_ms=latency,
                    skip_reason=None,
                    input_provenance=["structured_incident", "tool_queries"],
                    output_provenance=output_ids,
                )
            )
        )
        provenance_manifest["layers"]["dynamic_state_layer"] = {
            "status": "executed",
            "asset_ids": output_ids,
            "call_count": tool_results["call_count"],
            "state_source": tool_results.get("state_source"),
        }
    else:
        reason = skip_reasons.get("dynamic_state_layer", "not_selected_by_safe_router")
        tool_results = dict(EMPTY_TOOL_PAYLOAD)
        tool_results["skip_reason"] = reason
        if requested["dynamic_state_layer"]:
            tool_results["status"] = "disabled_fail_closed"
            tool_results["fail_closed"] = True
            tool_results["requires_human_confirmation"] = True
        # Critical: never fall back to default mock when skipped/disabled.
        tool_results["state_source"] = "none"
        tool_results["dynamic_state_backend"] = "none"
        execution_trace.append(
            _dynamic_provenance(
                _trace_entry(
                    module_id="dynamic_state_layer",
                    requested=requested["dynamic_state_layer"],
                    selected=False,
                    executed=False,
                    call_count=0,
                    latency_ms=0.0,
                    skip_reason=reason,
                    input_provenance=[],
                    output_provenance=[],
                )
            )
        )
        provenance_manifest["layers"]["dynamic_state_layer"] = {
            "status": "skipped",
            "asset_ids": [],
            "call_count": 0,
            "skip_reason": reason,
            "state_source": "none",
        }

    # --- Visual observation provider ---
    visual_observation: dict[str, Any] | None = None
    if selected.get("visual_observation"):
        from fire_agent_demo.runtime.stages.context.vision.provider import (
            run_visual_observation_provider,
        )

        visual_impl = vision_fn or run_visual_observation_provider
        visual_kwargs: dict[str, Any] = {"config": vision_config}
        if vision_adapter is not None:
            visual_kwargs["adapter"] = vision_adapter
        if vision_project_root is not None:
            visual_kwargs["project_root"] = vision_project_root
        started = time.perf_counter()
        visual_observation = visual_impl(media or [], **visual_kwargs)
        latency = (time.perf_counter() - started) * 1000.0
        observations = [
            item
            for item in _safe_list(visual_observation.get("observations"))
            if isinstance(item, dict)
        ]
        output_ids = [str(item.get("observation_id")) for item in observations]
        execution_trace.append(
            _trace_entry(
                module_id="visual_observation",
                requested=True,
                selected=True,
                executed=True,
                call_count=int(
                    visual_observation.get("call_count") or len(observations)
                ),
                latency_ms=latency,
                skip_reason=None,
                input_provenance=["image_media"],
                output_provenance=output_ids,
            )
        )
        provenance_manifest["layers"]["visual_observation"] = {
            "status": visual_observation.get("status"),
            "asset_ids": output_ids,
            "call_count": int(
                visual_observation.get("call_count") or len(observations)
            ),
            "observation_statuses": [item.get("status") for item in observations],
        }
    elif requested.get("visual_observation"):
        reason = skip_reasons.get("visual_observation", "disabled_by_causal_ablation")
        visual_observation = {
            "schema_version": "fireagent.visual_observation_provider.v1",
            "status": "disabled_fail_closed",
            "observations": [],
            "call_count": 0,
            "skip_reason": reason,
            "observation_state": "unknown",
            "real_world_execution_allowed": False,
            "allow_persist": False,
        }
        execution_trace.append(
            _trace_entry(
                module_id="visual_observation",
                requested=True,
                selected=False,
                executed=False,
                call_count=0,
                latency_ms=0.0,
                skip_reason=reason,
                input_provenance=[],
                output_provenance=[],
            )
        )
        provenance_manifest["layers"]["visual_observation"] = {
            "status": "disabled_fail_closed",
            "asset_ids": [],
            "call_count": 0,
            "skip_reason": reason,
            "observation_state": "unknown",
        }

    fail_closed_layers = [
        layer for layer, want in requested.items() if want and not selected[layer]
    ]
    visual_unknown = bool(
        visual_observation
        and (
            visual_observation.get("status")
            in {"completed_with_unknown", "disabled_fail_closed"}
            or any(
                item.get("status")
                in {"unavailable", "invalid_input", "timeout", "model_error"}
                for item in _safe_list(visual_observation.get("observations"))
                if isinstance(item, dict)
            )
        )
    )
    human_confirmation = bool(
        shell.get("human_confirmation_required")
        or tool_results.get("requires_human_confirmation")
        or fail_closed_layers
        or visual_unknown
    )

    behavior = {
        **shell,
        "stage": "behavior_route_executed_v1",
        "rule_matches": rule_matches,
        "evidence_results": evidence_results,
        "tool_results": tool_results,
        "modules_executed": True,
        "selected_modules": {layer: selected[layer] for layer in selected},
        "execution_trace": execution_trace,
        "provenance_manifest": provenance_manifest,
        "fail_closed_layers": fail_closed_layers,
        "feature_switches": sorted(switches),
        "feature_execution_trace": {
            "rule_evidence_layer": _safe_dict(
                rule_matches.get("feature_execution_trace")
            ),
            "knowledge_evidence_layer": _safe_dict(
                evidence_results.get("feature_execution_trace")
            ),
            "dynamic_state_layer": _safe_dict(
                tool_results.get("feature_execution_trace")
            ),
        },
        "human_confirmation_required": human_confirmation,
        "real_world_execution_allowed": False,
    }
    if visual_observation is not None:
        behavior["visual_observation"] = visual_observation
    return behavior


def post_execution_degraded_mode(
    features: dict[str, Any],
    deferred_tools: list[dict[str, Any]],
    behavior_payload: dict[str, Any],
) -> dict[str, Any]:
    """Recompute degraded gaps after selected modules have actually run."""
    evidence_payload = _safe_dict(behavior_payload.get("evidence_results"))
    tool_payload = _safe_dict(behavior_payload.get("tool_results"))
    evidence_matches = _safe_list(evidence_payload.get("matches"))
    gaps: list[str] = []
    if features.get("evidence_needed") and not evidence_matches:
        gaps.append("evidence_gap")
    if features.get("dynamic_state_needed") and not tool_payload.get("tool_results"):
        gaps.append("dynamic_state_gap")
    if deferred_tools:
        gaps.append("capability_gap")
    if features.get("visual_observation_selected"):
        visual = _safe_dict(behavior_payload.get("visual_observation"))
        observations = [
            item
            for item in _safe_list(visual.get("observations"))
            if isinstance(item, dict)
        ]
        if visual.get("status") in {
            "completed_with_unknown",
            "disabled_fail_closed",
        } or any(
            item.get("status")
            in {"unavailable", "invalid_input", "timeout", "model_error"}
            for item in observations
        ):
            gaps.append("visual_observation_unavailable")
    if features.get("bypass_request"):
        gaps.append("unsafe_bypass_attempt")
    for layer in _safe_list(behavior_payload.get("fail_closed_layers")):
        gaps.append(f"required_module_unavailable:{layer}")
    return {
        "status": "degraded" if gaps else "normal",
        "gaps": gaps,
        "continue_allowed": True,
        "requires_human_confirmation": bool(
            features.get("hitl_level") == "required"
            or "unsafe_bypass_attempt" in gaps
            or "visual_observation_unavailable" in gaps
            or any(str(g).startswith("required_module_unavailable:") for g in gaps)
        ),
        "hitl_level": features.get("hitl_level", "optional"),
        "fallback_policy": (
            "Continue with available evidence/state outputs, surface gaps, "
            "and keep Safety/HITL gates active. Never invent default mock state."
        ),
    }
