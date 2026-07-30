"""Forward verification-dependency closure over the target ACTAH snapshot."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ..contracts.common import stable_hash
from ..graph import ACTAHGraph, ACTAHNodeType
from .contracts import AssuranceSemanticDiff, VerificationDependencyClosure


_GLOBAL_CONTEXT_CHANGES = frozenset(
    {"POLICY_BUNDLE", "RESOURCE_BUNDLE", "VERIFIER_VERSIONS", "ACTION_CATALOG"}
)


class VerificationDependencyClosureAnalyzer:
    """Compute every downstream verifier consumer of a semantic change."""

    def analyze(
        self,
        *,
        old_graph: ACTAHGraph,
        new_graph: ACTAHGraph,
        semantic_diff: AssuranceSemanticDiff,
        invalidation_result: Any | None = None,
    ) -> VerificationDependencyClosure:
        del old_graph  # Old identity was already accounted for by semantic diff.
        directly_changed = set(semantic_diff.structurally_changed_objects)
        directly_changed.update(semantic_diff.semantically_changed_objects)
        directly_changed.update(semantic_diff.new_objects)
        directly_changed.update(semantic_diff.removed_objects)
        directly_changed.update(semantic_diff.invalidated_objects)
        directly_changed.update(
            f"DEPENDENCY:{item}"
            for item in (
                *semantic_diff.status_changed_dependency_ids,
                *semantic_diff.version_changed_dependency_ids,
                *semantic_diff.temporal_changed_dependency_ids,
            )
        )
        if invalidation_result is not None:
            directly_changed.update(
                f"ACTION:{item}"
                for item in getattr(invalidation_result, "affected_action_ids", ())
            )
            directly_changed.update(
                f"STEP:{item}"
                for item in getattr(invalidation_result, "affected_plan_step_ids", ())
            )
        node_seeds: set[str] = set()
        unknown_scope = set(semantic_diff.unknown_change_objects)
        for object_id in sorted(directly_changed):
            kind, _, identifier = object_id.partition(":")
            matches = []
            for node in new_graph.nodes:
                dependency_id = str(node.payload.get("dependency_id") or "")
                if kind == "DEPENDENCY" and (
                    dependency_id == identifier
                    or identifier in node.provenance.related_record_ids
                    or identifier
                    in {
                        str(item)
                        for edge in (
                            *new_graph.incoming(node.node_id),
                            *new_graph.outgoing(node.node_id),
                        )
                        for item in edge.source_record_ids
                    }
                ):
                    matches.append(node.node_id)
                elif kind == "ACTION" and (
                    node.node_type is ACTAHNodeType.ACTION
                    and node.canonical_source_id == identifier
                ):
                    matches.append(node.node_id)
                elif kind == "STEP" and (
                    node.node_type is ACTAHNodeType.PLAN_STEP
                    and node.canonical_source_id == identifier
                ):
                    matches.append(node.node_id)
            if matches:
                node_seeds.update(matches)
            elif kind not in {"REMOVED", "CONTEXT"}:
                unknown_scope.add(object_id)
        global_change = bool(
            _GLOBAL_CONTEXT_CHANGES & set(semantic_diff.context_changes)
        )
        if global_change:
            node_seeds.update(node.node_id for node in new_graph.nodes)
        visited = set(node_seeds)
        queue = sorted(node_seeds)
        while queue:
            current = queue.pop(0)
            for dependent in new_graph.dependents_of(current):
                if dependent.node_id not in visited:
                    visited.add(dependent.node_id)
                    queue.append(dependent.node_id)

        # Plan ordering is an authority dependency even when a graph projection is sparse.
        step_nodes = {
            node.canonical_source_id: node
            for node in new_graph.nodes
            if node.node_type is ACTAHNodeType.PLAN_STEP
        }
        affected_step_ids = {
            node.canonical_source_id
            for node in new_graph.nodes
            if node.node_id in visited and node.node_type is ACTAHNodeType.PLAN_STEP
        }
        children: dict[str, set[str]] = defaultdict(set)
        for edge in new_graph.hyperedges:
            if edge.relation_type.value != "DEPENDS_ON":
                continue
            source_steps = [
                new_graph.node_map[item].canonical_source_id
                for item in edge.source_node_ids
                if item in new_graph.node_map
                and new_graph.node_map[item].node_type is ACTAHNodeType.PLAN_STEP
            ]
            dependency_steps = [
                new_graph.node_map[item].canonical_source_id
                for item in edge.target_node_ids
                if item in new_graph.node_map
                and new_graph.node_map[item].node_type is ACTAHNodeType.PLAN_STEP
            ]
            for dependency_step in dependency_steps:
                children[dependency_step].update(source_steps)
        step_queue = sorted(affected_step_ids)
        while step_queue:
            current = step_queue.pop(0)
            for child in sorted(children.get(current, ())):
                if child not in affected_step_ids:
                    affected_step_ids.add(child)
                    step_queue.append(child)
                    node = next(
                        (
                            item
                            for item in new_graph.nodes
                            if item.node_type is ACTAHNodeType.PLAN_STEP
                            and item.canonical_source_id == child
                        ),
                        None,
                    )
                    if node:
                        visited.add(node.node_id)
                        for dependent in new_graph.dependents_of(node.node_id):
                            visited.add(dependent.node_id)

        affected_actions = {
            node.canonical_source_id
            for node in new_graph.nodes
            if node.node_id in visited and node.node_type is ACTAHNodeType.ACTION
        }
        step_action = {
            step_id: str(node.payload.get("action_id") or "")
            for step_id, node in step_nodes.items()
        }
        affected_actions.update(
            step_action[item] for item in affected_step_ids if item in step_action
        )
        affected_obligations = {
            node.canonical_source_id
            for node in new_graph.nodes
            if node.node_id in visited
            and node.node_type
            in {ACTAHNodeType.SAFETY_OBLIGATION, ACTAHNodeType.PRECONDITION}
        }
        affected_release = {
            node.canonical_source_id
            for node in new_graph.nodes
            if node.node_id in visited
            and node.node_type is ACTAHNodeType.RELEASE_OBLIGATION
        }
        affected_certificates = {
            node.canonical_source_id
            for node in new_graph.nodes
            if node.node_id in visited
            and node.node_type is ACTAHNodeType.ASSURANCE_CERTIFICATE
        }

        unaffected = set(new_graph.node_map) - visited
        undirected: dict[str, set[str]] = defaultdict(set)
        for edge in new_graph.hyperedges:
            members = set(edge.source_node_ids) | set(edge.target_node_ids)
            for left in members:
                for right in members - {left}:
                    undirected[left].add(right)
        components: list[tuple[str, ...]] = []
        remaining = set(unaffected)
        while remaining:
            seed = min(remaining)
            component = {seed}
            work = [seed]
            while work:
                current = work.pop(0)
                for neighbor in sorted(undirected.get(current, set()) & unaffected):
                    if neighbor not in component:
                        component.add(neighbor)
                        work.append(neighbor)
            remaining -= component
            components.append(tuple(sorted(component)))

        graph_valid = new_graph.graph_completeness_status.value == "COMPLETE"
        closure_complete = bool(
            semantic_diff.diff_complete and graph_valid and not unknown_scope
        )
        reasons = set()
        if not semantic_diff.diff_complete:
            reasons.add("SEMANTIC_DIFF_INCOMPLETE")
        if not graph_valid:
            reasons.add("GRAPH_COMPLETENESS_LOST")
        if unknown_scope:
            reasons.add("UNKNOWN_SCOPE_OBJECT")
        if global_change:
            reasons.add("GLOBAL_VERIFICATION_CONTEXT_CHANGED")
        if semantic_diff.removed_step_ids:
            reasons.add("PLAN_OBJECT_REMOVED")
        body = {
            "directly_changed_objects": tuple(sorted(directly_changed)),
            "transitively_affected_objects": tuple(sorted(visited - node_seeds)),
            "affected_action_ids": tuple(sorted(affected_actions)),
            "affected_plan_step_ids": tuple(sorted(affected_step_ids)),
            "affected_obligation_ids": tuple(sorted(affected_obligations)),
            "affected_certificate_ids": tuple(sorted(affected_certificates)),
            "affected_release_obligations": tuple(sorted(affected_release)),
            "unaffected_closed_components": tuple(sorted(components)),
            "unknown_scope_objects": tuple(sorted(unknown_scope)),
            "closure_complete": closure_complete,
            "reason_codes": tuple(sorted(reasons)),
            "closure_hash": "",
            "schema_version": "a-cham-verification-dependency-closure-v1",
        }
        body["closure_hash"] = stable_hash(
            {key: value for key, value in body.items() if key != "closure_hash"}
        )
        return VerificationDependencyClosure(**body)


__all__ = ["VerificationDependencyClosureAnalyzer"]
