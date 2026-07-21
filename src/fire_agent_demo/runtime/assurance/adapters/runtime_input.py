"""Normalize existing pipeline dictionaries without creating new authority."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable, Iterable, Mapping

from ..contracts import (
    DEPENDENCY_CATEGORY_NAMES,
    NORMALIZED_RUNTIME_SCHEMA_VERSION,
    NormalizedAssuranceRuntimeResult,
    stable_hash,
    utc_iso,
)
from .errors import NormalizationError


_KNOWN_TOP_LEVEL_FIELDS = {
    "scene_id",
    "schema_version",
    "incident_id",
    "scenario_id",
    "trace_id",
    "run_id",
    "incident",
    "incident_shell",
    "structured_incident",
    "input",
    "scenario",
    "state_snapshot",
    "state_input",
    "escp_result",
    "escp_decision",
    "agent_output",
    "agent_brain",
    "action_catalog",
    "candidate_actions",
    "evidence_registry",
    "risk_assessment",
    "safety_result",
    "safety_checker",
    "hitl_result",
    "final_gate_result",
    "deterministic_final_response",
    "final_decision",
    "resource_bundle_version",
    "resource_bundle_hash",
    "resource_manifest",
    "policy_bundle_version",
    "verifier_versions",
    "captured_at",
    "observed_at",
    "completed_at",
    "evaluation_time",
    "created_at",
    "completed_action_ids",
    "completed_step_ids",
    "real_world_execution_allowed",
    "allow_persist",
}


def _dict(value: Any) -> dict[str, Any]:
    return deepcopy(value) if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return deepcopy(value) if isinstance(value, list) else []


def _first_dict(payload: Mapping[str, Any], *keys: str) -> dict[str, Any]:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, dict):
            return deepcopy(value)
    return {}


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _timestamp(payload: Mapping[str, Any], clock: Callable[[], Any]) -> str:
    for key in (
        "captured_at",
        "observed_at",
        "completed_at",
        "evaluation_time",
        "created_at",
    ):
        if payload.get(key) is not None:
            return utc_iso(payload[key])
    return utc_iso(clock())


def _stable_id(prefix: str, value: Any) -> str:
    return f"{prefix}_{stable_hash(value)[:24].upper()}"


def _nested(
    runtime_result: Mapping[str, Any], primary: str, *fallbacks: str
) -> dict[str, Any]:
    value = runtime_result.get(primary)
    if isinstance(value, dict):
        return deepcopy(value)
    for fallback in fallbacks:
        value = runtime_result.get(fallback)
        if isinstance(value, dict):
            return deepcopy(value)
    return {}


def _extract_scene_incident(
    runtime_result: Mapping[str, Any],
) -> tuple[str, str, list[str]]:
    incident = _first_dict(
        runtime_result, "incident", "structured_incident", "incident_shell"
    )
    input_payload = _first_dict(runtime_result, "input", "scenario")
    scene_id = _text(
        runtime_result.get("scene_id")
        or incident.get("scene_id")
        or input_payload.get("scene_id")
        or runtime_result.get("scenario_id")
    )
    incident_id = _text(
        runtime_result.get("incident_id")
        or incident.get("incident_id")
        or incident.get("id")
        or input_payload.get("incident_id")
    )
    errors: list[str] = []
    if scene_id is None:
        scene_id = "UNKNOWN_SCENE"
        errors.append("missing_scene_id")
    if incident_id is None:
        incident_id = "UNKNOWN_INCIDENT"
        errors.append("missing_incident_id")
    return scene_id, incident_id, errors


def _extract_versions(
    runtime_result: Mapping[str, Any],
    escp: Mapping[str, Any],
    safety: Mapping[str, Any],
    hitl: Mapping[str, Any],
    final_gate: Mapping[str, Any],
    evidence_registry: Mapping[str, Any],
) -> tuple[str | None, str | None, dict[str, str]]:
    resource = _text(
        runtime_result.get("resource_bundle_version")
        or _dict(runtime_result.get("resource_manifest")).get("bundle_version")
        or evidence_registry.get("resource_bundle_version")
    )
    policy_trace = _dict(safety.get("policy_trace"))
    policy = _text(
        runtime_result.get("policy_bundle_version")
        or policy_trace.get("policy_bundle_id")
        or policy_trace.get("policy_bundle_sha256")
    )
    receipt = _dict(hitl.get("hitl_release_receipt"))
    versions: dict[str, str] = {}
    for name, payload, default in (
        ("escp", escp, "escp-agent-decision-v1"),
        ("safety", safety, "unknown"),
        ("hitl", receipt, "unknown"),
        ("final_gate", final_gate, "unknown"),
    ):
        value = _text(
            payload.get("schema_version") or payload.get("receipt_schema_version")
        )
        versions[name] = value or default
    configured = runtime_result.get("verifier_versions")
    if isinstance(configured, dict):
        for key, value in configured.items():
            if _text(key) and _text(value):
                versions[str(key)] = str(value)
    return resource, policy, dict(sorted(versions.items()))


def _extract_hitl(
    safety: Mapping[str, Any], hitl: Mapping[str, Any], escp: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    requirements = _list(safety.get("required_confirmations"))
    if not requirements:
        requirements = [
            {
                "confirmation_id": str(item),
                "status": "pending",
                "source": "escp.required_confirmations",
            }
            for item in _list(escp.get("required_confirmations"))
        ]
    receipt = _dict(hitl.get("hitl_release_receipt"))
    receipts = [receipt] if receipt else []
    receipts.extend(_list(hitl.get("confirmation_tasks")))
    return [item for item in requirements if isinstance(item, dict)], [
        item for item in receipts if isinstance(item, dict)
    ]


def _dependency_categories(
    actions: Iterable[Mapping[str, Any]],
    supports: Iterable[Mapping[str, Any]],
    preconditions: Iterable[Mapping[str, Any]],
    hitl_requirements: Iterable[Mapping[str, Any]],
) -> list[str]:
    categories = {"RESOURCE", "AUTHORITY", "RELEASE_OBLIGATION"}
    for action in actions:
        if action.get("supporting_rule_ids"):
            categories.add("RULE")
        if (
            action.get("supporting_evidence_chunk_ids")
            or action.get("supporting_triple_ids")
            or action.get("supporting_graph_path_ids")
        ):
            categories.add("EVIDENCE")
        if action.get("supporting_state_ids"):
            categories.add("STATE")
        if action.get("preconditions") or action.get("dependencies"):
            categories.add("PRECONDITION")
    for support in supports:
        if support.get("rule_supports"):
            categories.add("RULE")
        if (
            support.get("evidence_supports")
            or support.get("triple_supports")
            or support.get("graph_path_supports")
        ):
            categories.add("EVIDENCE")
        if support.get("state_supports"):
            categories.add("STATE")
    if list(preconditions):
        categories.add("PRECONDITION")
    if list(hitl_requirements):
        categories.add("CONFIRMATION")
    return sorted(categories & DEPENDENCY_CATEGORY_NAMES)


def normalize_runtime_result(
    runtime_result: Mapping[str, Any],
    *,
    state_input: Mapping[str, Any] | None = None,
    clock: Callable[[], Any],
    source: str = "existing_runtime_normalizer",
) -> NormalizedAssuranceRuntimeResult:
    """Create one strict intermediate result from existing stage outputs."""
    if not isinstance(runtime_result, Mapping):
        raise NormalizationError("runtime_result must be a mapping")
    payload = deepcopy(dict(runtime_result))
    created = _timestamp(payload, clock)
    scene_id, incident_id, errors = _extract_scene_incident(payload)
    warnings = sorted(
        f"ignored_unknown_runtime_field:{key}"
        for key in set(payload) - _KNOWN_TOP_LEVEL_FIELDS
    )
    agent = _nested(payload, "agent_output", "agent_brain")
    escp = _nested(payload, "escp_result", "escp_decision")
    if not escp and isinstance(agent.get("escp_decision"), dict):
        escp = _dict(agent["escp_decision"])
    safety = _nested(payload, "safety_result", "safety_checker")
    hitl = _dict(payload.get("hitl_result"))
    final_gate = _nested(
        payload, "final_gate_result", "deterministic_final_response", "final_decision"
    )
    evidence_registry = _dict(payload.get("evidence_registry")) or _dict(
        agent.get("evidence_registry")
    )
    catalog = _list(agent.get("action_catalog")) or _list(payload.get("action_catalog"))
    catalog = [
        deepcopy(item)
        for item in catalog
        if isinstance(item, dict) and _text(item.get("action_id"))
    ]
    catalog_ids = [str(item["action_id"]) for item in catalog]
    if len(catalog_ids) != len(set(catalog_ids)):
        errors.append("duplicate_action_catalog_id")
    catalog_lookup = {str(item["action_id"]): item for item in catalog}
    candidate_ids = [
        str(item.get("action_id"))
        for item in _list(agent.get("candidate_actions"))
        if isinstance(item, dict) and item.get("action_id")
    ]
    external_candidates = sorted(set(candidate_ids) - set(catalog_lookup))
    if external_candidates:
        errors.append("catalog_external_candidate:" + ",".join(external_candidates))
    selected_id = _text(escp.get("selected_plan_id"))
    plans = [
        item for item in _list(escp.get("candidate_plans")) if isinstance(item, dict)
    ]
    selected_plan = (
        next(
            (
                deepcopy(item)
                for item in plans
                if str(item.get("plan_id")) == selected_id
            ),
            {},
        )
        if selected_id
        else {}
    )
    if not selected_plan:
        errors.append("missing_selected_plan")
    ordered_action_ids = [
        str(item)
        for item in _list(selected_plan.get("ordered_action_ids"))
        if _text(item)
    ]
    if not ordered_action_ids:
        errors.append("selected_plan_has_no_ordered_actions")
    if len(ordered_action_ids) != len(set(ordered_action_ids)):
        errors.append("duplicate_action_in_selected_plan")
    external_selected = sorted(set(ordered_action_ids) - set(catalog_lookup))
    if external_selected:
        errors.append("catalog_external_selected_action:" + ",".join(external_selected))
    selected_actions = [
        deepcopy(item)
        for item in _list(escp.get("selected_actions"))
        if isinstance(item, dict) and item.get("action_id")
    ]
    selected_action_ids = [str(item["action_id"]) for item in selected_actions]
    if selected_action_ids and selected_action_ids != ordered_action_ids:
        errors.append("selected_actions_do_not_match_plan_order")
    if selected_id is None:
        selected_id = _stable_id(
            "PLAN",
            {
                "scene_id": scene_id,
                "incident_id": incident_id,
                "actions": ordered_action_ids,
            },
        )
    proof_by_action = {
        str(item.get("action_id")): deepcopy(item)
        for item in _list(escp.get("proof_carrying_supports"))
        if isinstance(item, dict) and item.get("action_id")
    }
    if not proof_by_action and isinstance(agent.get("proof_carrying_supports"), list):
        proof_by_action = {
            str(item.get("action_id")): deepcopy(item)
            for item in agent["proof_carrying_supports"]
            if isinstance(item, dict) and item.get("action_id")
        }
    action_supports = [
        proof_by_action[action_id]
        for action_id in ordered_action_ids
        if action_id in proof_by_action
    ]
    action_preconditions: list[dict[str, Any]] = []
    for action_id in ordered_action_ids:
        action = catalog_lookup.get(action_id, {})
        action_preconditions.append(
            {
                "action_id": action_id,
                "preconditions": deepcopy(action.get("preconditions") or []),
            }
        )
    action_ordering = [
        deepcopy(item)
        for item in _list(selected_plan.get("dependencies"))
        if isinstance(item, dict)
    ]
    for item in action_ordering:
        action_id = _text(item.get("action_id"))
        if action_id and action_id not in ordered_action_ids:
            errors.append(f"ordering_unknown_action:{action_id}")
        for required in _list(item.get("depends_on")):
            if str(required) not in ordered_action_ids:
                errors.append(f"ordering_unknown_dependency:{action_id}:{required}")
    index = {
        action_id: position for position, action_id in enumerate(ordered_action_ids)
    }
    for item in action_ordering:
        action_id = str(item.get("action_id") or "")
        for required in _list(item.get("depends_on")):
            if (
                str(required) in index
                and action_id in index
                and index[str(required)] >= index[action_id]
            ):
                errors.append(f"ordering_violation:{action_id}:{required}")
    graph: dict[str, list[str]] = {action_id: [] for action_id in ordered_action_ids}
    for item in action_ordering:
        action_id = str(item.get("action_id") or "")
        graph.setdefault(action_id, []).extend(
            str(value) for value in _list(item.get("depends_on"))
        )
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> None:
        if node in visiting:
            errors.append(f"cyclic_ordering:{node}")
            return
        if node in visited:
            return
        visiting.add(node)
        for dependency in graph.get(node, []):
            visit(dependency)
        visiting.remove(node)
        visited.add(node)

    for node in sorted(graph):
        visit(node)
    completed_actions = {
        str(item) for item in _list(payload.get("completed_action_ids"))
    }
    completed_steps_input = {
        str(item) for item in _list(payload.get("completed_step_ids"))
    }
    plan_steps: list[dict[str, Any]] = []
    step_by_action: dict[str, str] = {}
    for ordinal, action_id in enumerate(ordered_action_ids):
        step_id = _stable_id(
            "STEP", {"plan_id": selected_id, "ordinal": ordinal, "action_id": action_id}
        )
        step_by_action[action_id] = step_id
        action = catalog_lookup.get(action_id, {})
        plan_steps.append(
            {
                "step_id": step_id,
                "step_index": ordinal,
                "ordinal": ordinal,
                "action_id": action_id,
                "status": "COMPLETED"
                if action_id in completed_actions or step_id in completed_steps_input
                else "PLANNED",
                "predecessor_step_ids": [plan_steps[-1]["step_id"]]
                if plan_steps
                else [],
                "dependency_step_ids": sorted(
                    step_by_action[str(item)]
                    for dependency in action_ordering
                    if str(dependency.get("action_id")) == action_id
                    for item in _list(dependency.get("depends_on"))
                    if str(item) in step_by_action
                ),
                "source_candidate_id": _text(
                    action.get("candidate_id")
                    or action.get("action_reference")
                    or action_id
                ),
                "rationale_reference": _text(
                    action.get("rationale_reference")
                    or agent.get("trace_id")
                    or payload.get("trace_id")
                ),
                "action_label": _text(action.get("title") or action.get("label")),
                "original_action_reference": _text(
                    action.get("action_reference") or action_id
                ),
            }
        )
    completed_step_ids = [
        step["step_id"] for step in plan_steps if step["status"] == "COMPLETED"
    ]
    mandatory = [
        str(item)
        for item in _list(
            _dict(agent.get("decision_envelope")).get("mandatory_actions")
        )
        if _text(item)
    ]
    forbidden = [
        str(item)
        for item in _list(
            _dict(agent.get("decision_envelope")).get("forbidden_action_ids")
        )
        if _text(item)
    ]
    blocked = [
        str(item.get("blocked_action_id") or item.get("action_id"))
        for item in _list(
            _dict(agent.get("decision_envelope")).get("mandatory_blocked_actions")
        )
        if isinstance(item, dict)
        and _text(item.get("blocked_action_id") or item.get("action_id"))
    ]
    hitl_requirements, hitl_receipts = _extract_hitl(safety, hitl, escp)
    resource_version, policy_version, verifier_versions = _extract_versions(
        payload, escp, safety, hitl, final_gate, evidence_registry
    )
    if not safety:
        warnings.append("missing_safety_verification")
    if not final_gate:
        warnings.append("missing_final_gate_result")
    required_ids = {
        str(item.get("confirmation_id"))
        for item in hitl_requirements
        if item.get("confirmation_id")
    }
    if required_ids and not hitl_receipts:
        warnings.append("missing_hitl_receipt")
    if not resource_version:
        warnings.append("missing_resource_bundle_version")
    if not policy_version:
        warnings.append("missing_policy_bundle_version")
    if (
        payload.get("real_world_execution_allowed") is True
        or payload.get("allow_persist") is True
    ):
        errors.append("unsafe_runtime_invariant_true")
    source_artifacts = {
        "runtime_schema_version": _text(payload.get("schema_version")) or "unknown",
        "escp_schema_version": _text(escp.get("schema_version")) or "unknown",
        "safety_schema_version": _text(safety.get("schema_version")) or "unknown",
        "final_gate_schema_version": _text(final_gate.get("schema_version"))
        or "unknown",
        "hitl_receipt_schema_version": _text(
            _dict(hitl.get("hitl_release_receipt")).get("receipt_schema_version")
        )
        or "unknown",
        "action_catalog_hash": stable_hash(catalog),
        "resource_bundle_version": resource_version,
        "policy_bundle_version": policy_version,
    }
    expected_categories = _dependency_categories(
        [
            catalog_lookup[action_id]
            for action_id in ordered_action_ids
            if action_id in catalog_lookup
        ],
        action_supports,
        action_preconditions,
        hitl_requirements,
    )
    if errors:
        status = "INVALID"
    elif any(
        item in warnings
        for item in (
            "missing_safety_verification",
            "missing_final_gate_result",
            "missing_hitl_receipt",
        )
    ):
        status = "INCOMPLETE"
    elif warnings:
        status = "PARTIAL"
    else:
        status = "COMPLETE"
    trace_id = _text(payload.get("trace_id") or agent.get("trace_id")) or _stable_id(
        "TRACE",
        {"scene_id": scene_id, "incident_id": incident_id, "plan_id": selected_id},
    )
    run_id = _text(payload.get("run_id")) or _stable_id(
        "RUN", {"trace_id": trace_id, "plan_id": selected_id}
    )
    provenance = {
        "normalizer": source,
        "source_paths": {
            "escp": "runtime.stages.decision.escp.run_escp",
            "safety": "runtime.stages.safety.checker.run_safety_checker",
            "hitl": "runtime.stages.safety.hitl.run_human_in_the_loop",
            "final_gate": "runtime.stages.output.final_gate.apply_final_gate",
        },
        "trace_id": trace_id,
        "run_id": run_id,
    }
    return NormalizedAssuranceRuntimeResult(
        scene_id=scene_id,
        incident_id=incident_id,
        trace_id=trace_id,
        run_id=run_id,
        state_snapshot=deepcopy(dict(state_input))
        if isinstance(state_input, Mapping)
        else (_dict(payload.get("state_snapshot")) or None),
        selected_plan=selected_plan,
        plan_steps=plan_steps,
        completed_step_ids=completed_step_ids,
        action_catalog=catalog,
        action_supports=action_supports,
        action_preconditions=action_preconditions,
        action_ordering=action_ordering,
        mandatory_actions=sorted(set(mandatory)),
        forbidden_actions=sorted(set(forbidden)),
        blocked_actions=sorted(set(blocked)),
        escp_verification=escp.get("verification_result")
        if isinstance(escp.get("verification_result"), dict)
        else {},
        safety_verification=safety,
        hitl_requirements=hitl_requirements,
        hitl_receipts=hitl_receipts,
        final_gate_result=final_gate,
        resource_bundle_version=resource_version,
        policy_bundle_version=policy_version,
        verifier_versions=verifier_versions,
        source_artifacts=source_artifacts,
        expected_dependency_categories=expected_categories,
        normalization_status=status,
        normalization_warnings=sorted(set(warnings)),
        normalization_errors=sorted(set(errors)),
        schema_version=NORMALIZED_RUNTIME_SCHEMA_VERSION,
        created_at=created,
        updated_at=created,
        source=source,
        provenance=provenance,
        metadata={
            "ignored_runtime_fields": sorted(set(payload) - _KNOWN_TOP_LEVEL_FIELDS)
        },
        real_world_execution_allowed=False,
    )


__all__ = ["normalize_runtime_result"]
