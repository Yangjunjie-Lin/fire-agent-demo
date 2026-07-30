"""Stable semantic identities used by diff, reuse, and cache decisions."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Iterable, Mapping, Sequence

from ..contracts import PlanDependency, PlanVersion
from ..contracts.common import stable_hash
from .contracts import AssuranceBundle


_DISPLAY_ONLY_FIELDS = frozenset(
    {
        "display_label",
        "display_text",
        "label",
        "title",
        "rationale",
        "rationale_ref",
        "description",
        "ui_text",
        "metadata",
    }
)
_STRUCTURAL_STEP_FIELDS = frozenset(
    {
        "step_id",
        "ordinal",
        "step_index",
        "predecessor_step_ids",
        "dependency_step_ids",
        "status",
    }
)


def _semantic_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            str(key): _semantic_value(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
            if str(key) not in _DISPLAY_ONLY_FIELDS
        }
    if isinstance(value, (list, tuple)):
        return [_semantic_value(item) for item in value]
    return deepcopy(value)


def dependency_semantic_projection(dependency: PlanDependency) -> dict[str, Any]:
    return {
        "action_id": dependency.action_id,
        "dependency_type": dependency.dependency_type,
        "dependency_source_id": dependency.dependency_source_id,
        "source_version": dependency.source_version,
        "relation_type": dependency.relation_type,
        "logical_operator": dependency.logical_operator,
        "logical_group_semantics": dependency.metadata.get("logical_group_semantics")
        or dependency.logical_group_id,
        "is_hard": dependency.is_hard,
        "criticality": dependency.criticality,
        "current_status": dependency.current_status,
        "validation_status": dependency.validation_status,
        "review_status": dependency.review_status,
        "authority_level": dependency.authority_level,
        "snapshot_id": dependency.snapshot_id,
        "valid_from": dependency.valid_from,
        "valid_until": dependency.valid_until,
        "propagation_policy": dependency.propagation_policy,
        "source_hash": dependency.provenance.get("source_hash"),
        "state_field": dependency.metadata.get("state_field"),
        "threshold": _semantic_value(dependency.metadata.get("threshold")),
        "schema_version": dependency.schema_version,
    }


def dependency_fingerprint(dependency: PlanDependency) -> str:
    return stable_hash(dependency_semantic_projection(dependency))


def dependency_match_key(dependency: PlanDependency) -> tuple[str, ...]:
    """Cross-version matching key that excludes database and PlanVersion IDs."""

    return (
        dependency.action_id,
        dependency.dependency_type,
        dependency.dependency_source_id,
        dependency.relation_type,
        dependency.logical_operator,
        str(dependency.metadata.get("state_field") or ""),
    )


def dependency_set_fingerprint(dependencies: Iterable[PlanDependency]) -> str:
    return stable_hash(sorted(dependency_fingerprint(item) for item in dependencies))


def _step_maps(
    plan_version: PlanVersion,
) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    by_id = {str(item["step_id"]): item for item in plan_version.plan_steps}
    action_by_step = {
        step_id: str(step["action_id"]) for step_id, step in by_id.items()
    }
    return by_id, action_by_step


def ordering_context_projection(
    plan_version: PlanVersion, action_id: str
) -> dict[str, Any]:
    by_id, action_by_step = _step_maps(plan_version)
    step = next(
        (
            item
            for item in plan_version.plan_steps
            if str(item["action_id"]) == action_id
        ),
        None,
    )
    if step is None:
        return {"action_id": action_id, "missing": True}
    step_id = str(step["step_id"])
    predecessors = {
        action_by_step.get(str(item), f"UNKNOWN_STEP:{item}")
        for field in ("predecessor_step_ids", "dependency_step_ids")
        for item in step.get(field, ())
    }
    successors = set()
    for candidate_id, candidate in by_id.items():
        if step_id in {
            str(item)
            for field in ("predecessor_step_ids", "dependency_step_ids")
            for item in candidate.get(field, ())
        }:
            successors.add(action_by_step[candidate_id])
    return {
        "action_id": action_id,
        "ordinal": int(step.get("ordinal", step.get("step_index", -1))),
        "predecessor_action_ids": sorted(predecessors),
        "successor_action_ids": sorted(successors),
        "step_role": step.get("role") or step.get("step_role") or "PLAN_ACTION",
        "scope": step.get("scope") or "PLAN",
        "completion_status": step.get("status") or "UNKNOWN",
    }


def ordering_context_fingerprint(plan_version: PlanVersion, action_id: str) -> str:
    return stable_hash(ordering_context_projection(plan_version, action_id))


def action_instance_projection(
    plan_version: PlanVersion,
    action_id: str,
    dependencies: Sequence[PlanDependency],
    *,
    action_catalog_version: str,
) -> dict[str, Any]:
    step = next(
        (
            item
            for item in plan_version.plan_steps
            if str(item["action_id"]) == action_id
        ),
        None,
    )
    if step is None:
        return {"canonical_action_id": action_id, "missing": True}
    parameters = {
        key: _semantic_value(value)
        for key, value in step.items()
        if key not in _DISPLAY_ONLY_FIELDS
        and key not in _STRUCTURAL_STEP_FIELDS
        and key not in {"action_id", "source_candidate_id"}
    }
    scoped = [item for item in dependencies if item.action_id == action_id]
    return {
        "canonical_action_id": action_id,
        "action_parameters": parameters,
        "plan_step_role": step.get("role") or step.get("step_role") or "PLAN_ACTION",
        "preconditions": sorted(
            dependency_fingerprint(item)
            for item in scoped
            if item.dependency_type == "PRECONDITION"
        ),
        "input_dependencies": sorted(
            dependency_fingerprint(item)
            for item in scoped
            if item.relation_type in {"SUPPORTS", "REQUIRES", "SATISFIES", "DEPENDS_ON"}
        ),
        "output_dependencies": sorted(
            dependency_fingerprint(item)
            for item in scoped
            if item.relation_type in {"ENABLES", "INVALIDATES"}
        ),
        "resource_requirements": sorted(
            dependency_fingerprint(item)
            for item in scoped
            if item.dependency_type == "RESOURCE"
        ),
        "confirmation_requirements": sorted(
            dependency_fingerprint(item)
            for item in scoped
            if item.dependency_type == "CONFIRMATION"
        ),
        "policy_action_catalog_version": action_catalog_version,
    }


def action_instance_fingerprint(
    plan_version: PlanVersion,
    action_id: str,
    dependencies: Sequence[PlanDependency],
    *,
    action_catalog_version: str,
) -> str:
    return stable_hash(
        action_instance_projection(
            plan_version,
            action_id,
            dependencies,
            action_catalog_version=action_catalog_version,
        )
    )


def plan_step_fingerprint(
    plan_version: PlanVersion,
    action_id: str,
    dependencies: Sequence[PlanDependency],
    *,
    action_catalog_version: str,
) -> str:
    return stable_hash(
        {
            "action_instance_fingerprint": action_instance_fingerprint(
                plan_version,
                action_id,
                dependencies,
                action_catalog_version=action_catalog_version,
            ),
            "ordering_context": ordering_context_projection(plan_version, action_id),
        }
    )


def action_dependency_closure_fingerprint(
    bundle: AssuranceBundle, action_id: str
) -> str:
    action_node = next(
        (
            node
            for node in bundle.graph.nodes
            if node.node_type.value == "ACTION"
            and node.canonical_source_id == action_id
        ),
        None,
    )
    if action_node is None:
        return stable_hash({"action_id": action_id, "missing": True})
    visited: set[str] = set()
    queue = [action_node.node_id]
    while queue:
        current = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)
        queue.extend(
            item.node_id
            for item in bundle.graph.dependencies_of(current)
            if item.node_id not in visited
            and item.node_type.value
            not in {"ASSURANCE_CERTIFICATE", "PLAN_STEP", "ACTION"}
        )
    nodes = []
    for node_id in sorted(visited):
        node = bundle.graph.node_map[node_id]
        nodes.append(
            {
                "node_type": node.node_type.value,
                "canonical_source_id": node.canonical_source_id,
                "status": node.status.value,
                "source_version": node.source_version,
                "snapshot_id": node.snapshot_id,
                "valid_from": node.valid_from,
                "valid_until": node.valid_until,
                "authority": node.authority_level.value
                if node.authority_level
                else None,
                "source_hash": node.payload.get("source_record_hash"),
                "dependency_semantics": {
                    key: value
                    for key, value in node.payload.items()
                    if key not in {"dependency_id", "source_record_id"}
                }
                if node.payload.get("dependency_id")
                else None,
            }
        )
    nodes.sort(key=stable_hash)
    return stable_hash(nodes)


def verification_context_projection(
    bundle: AssuranceBundle,
    *,
    action_id: str | None,
    dependency_closure_hash: str,
) -> dict[str, Any]:
    ordering = (
        ordering_context_projection(bundle.plan_version, action_id)
        if action_id
        else [
            ordering_context_projection(bundle.plan_version, str(step["action_id"]))
            for step in bundle.plan_version.plan_steps
        ]
    )
    return {
        "verifier_versions": dict(sorted(bundle.verifier_versions.items())),
        "policy_bundle_version": bundle.policy_bundle_version,
        "resource_bundle_hash": bundle.resource_bundle_hash,
        "snapshot_id": bundle.snapshot_id,
        "dependency_closure_hash": dependency_closure_hash,
        "plan_ordering_context": ordering,
        "hitl_context": _semantic_value(bundle.confirmation_context),
        "action_catalog_version": bundle.action_catalog_version,
    }


def verification_context_fingerprint(
    bundle: AssuranceBundle,
    *,
    action_id: str | None,
    dependency_closure_hash: str,
) -> str:
    return stable_hash(
        verification_context_projection(
            bundle,
            action_id=action_id,
            dependency_closure_hash=dependency_closure_hash,
        )
    )


__all__ = [
    "action_dependency_closure_fingerprint",
    "action_instance_fingerprint",
    "action_instance_projection",
    "dependency_fingerprint",
    "dependency_match_key",
    "dependency_semantic_projection",
    "dependency_set_fingerprint",
    "ordering_context_fingerprint",
    "ordering_context_projection",
    "plan_step_fingerprint",
    "verification_context_fingerprint",
    "verification_context_projection",
]
