"""Deterministic affected PlanStep segment decomposition."""

from __future__ import annotations

from collections import deque
from dataclasses import replace

from ..contracts import PlanVersion
from ..contracts.common import stable_hash
from ..invalidation import InvalidationPropagationResult
from .contracts import AffectedSegment, SegmentAnalysis


class AffectedSegmentDecomposer:
    def analyze(
        self,
        *,
        plan_version: PlanVersion,
        propagation_result: InvalidationPropagationResult,
    ) -> SegmentAnalysis:
        steps = {str(item["step_id"]): item for item in plan_version.plan_steps}
        ordinal = {step_id: int(item["ordinal"]) for step_id, item in steps.items()}
        parents: dict[str, set[str]] = {step_id: set() for step_id in steps}
        children: dict[str, set[str]] = {step_id: set() for step_id in steps}
        unknown_references: set[str] = set()
        for step_id, step in steps.items():
            for field in ("predecessor_step_ids", "dependency_step_ids"):
                for raw_parent in step.get(field, []):
                    parent = str(raw_parent)
                    if parent not in steps:
                        unknown_references.add(parent)
                        continue
                    parents[step_id].add(parent)
                    children[parent].add(step_id)

        indegree = {key: len(value) for key, value in parents.items()}
        queue = deque(sorted(key for key, value in indegree.items() if value == 0))
        visited: list[str] = []
        while queue:
            current = queue.popleft()
            visited.append(current)
            for child in sorted(children[current]):
                indegree[child] -= 1
                if indegree[child] == 0:
                    queue.append(child)
        cycle = len(visited) != len(steps)
        if cycle or unknown_references:
            draft = SegmentAnalysis(
                segments=(),
                independent_affected_regions=0,
                cycle_detected=cycle,
                analysis_complete=False,
                reason_codes=("ANALYSIS_INCOMPLETE",),
                analysis_hash="",
            )
            return replace(draft, analysis_hash=stable_hash(draft.semantic_dict()))

        affected = (
            set(propagation_result.affected_plan_step_ids)
            | set(propagation_result.affected_downstream_step_ids)
        ) & set(steps)
        undirected = {
            key: (parents[key] | children[key]) & affected for key in affected
        }
        components: list[set[str]] = []
        unseen = set(affected)
        while unseen:
            seed = min(unseen, key=lambda item: (ordinal[item], item))
            component: set[str] = set()
            work = deque([seed])
            while work:
                current = work.popleft()
                if current in component:
                    continue
                component.add(current)
                unseen.discard(current)
                work.extend(sorted(undirected[current] - component))
            components.append(component)

        def ancestors(ids: set[str]) -> set[str]:
            result: set[str] = set()
            work = deque(sorted(ids))
            while work:
                current = work.popleft()
                for parent in sorted(parents[current]):
                    if parent not in result:
                        result.add(parent)
                        work.append(parent)
            return result

        def descendants(ids: set[str]) -> set[str]:
            result: set[str] = set()
            work = deque(sorted(ids))
            while work:
                current = work.popleft()
                for child in sorted(children[current]):
                    if child not in result:
                        result.add(child)
                        work.append(child)
            return result

        all_step_ids = set(steps)
        critical_obligations = tuple(
            sorted(
                set(propagation_result.invalidated_obligation_ids)
                | set(propagation_result.unknown_obligation_ids)
                | set(propagation_result.conflicted_obligation_ids)
            )
        )
        segments: list[AffectedSegment] = []
        for component in sorted(
            components, key=lambda item: min((ordinal[value], value) for value in item)
        ):
            members = tuple(sorted(component, key=lambda item: (ordinal[item], item)))
            entry = tuple(
                sorted({p for item in component for p in parents[item] - component})
            )
            exit_ids = tuple(
                sorted({c for item in component for c in children[item] - component})
            )
            upstream = ancestors(component) - component - affected
            downstream = descendants(component) & affected
            related = ancestors(component) | descendants(component) | component
            parallel = all_step_ids - related
            identity = {
                "plan_version_id": plan_version.plan_version_id,
                "members": members,
                "entry": entry,
                "exit": exit_ids,
            }
            segments.append(
                AffectedSegment(
                    segment_id=f"ASEG_{stable_hash(identity)[:24].upper()}",
                    start_step=members[0],
                    end_step=members[-1],
                    member_steps=members,
                    entry_dependencies=entry,
                    exit_dependencies=exit_ids,
                    upstream_unaffected_steps=tuple(
                        sorted(upstream, key=lambda item: (ordinal[item], item))
                    ),
                    downstream_affected_steps=tuple(
                        sorted(downstream, key=lambda item: (ordinal[item], item))
                    ),
                    parallel_independent_steps=tuple(
                        sorted(parallel, key=lambda item: (ordinal[item], item))
                    ),
                    critical_obligations_in_segment=critical_obligations,
                )
            )
        reasons = () if affected else ("NO_AFFECTED_SCOPE",)
        draft = SegmentAnalysis(
            segments=tuple(segments),
            independent_affected_regions=len(segments),
            cycle_detected=False,
            analysis_complete=True,
            reason_codes=reasons,
            analysis_hash="",
        )
        return replace(draft, analysis_hash=stable_hash(draft.semantic_dict()))


__all__ = ["AffectedSegmentDecomposer"]
