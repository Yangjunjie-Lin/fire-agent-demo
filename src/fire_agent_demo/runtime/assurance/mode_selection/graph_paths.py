"""Target-focused assurance proof-path enumeration shared by Prompt 7 analyzers."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from ..graph import (
    ACTAHGraph,
    ACTAHNode,
    ACTAHNodeType,
    ACTAHRelationType,
    AssuranceStatus,
    LogicalOperator,
)
from .config import ModeSelectionConfig


_GUARANTEE_RELATIONS = frozenset(
    {
        ACTAHRelationType.SUPPORTS,
        ACTAHRelationType.REQUIRES,
        ACTAHRelationType.SATISFIES,
        ACTAHRelationType.ENABLES,
        ACTAHRelationType.CONFIRMS,
        ACTAHRelationType.DEPENDS_ON,
        ACTAHRelationType.JUSTIFIES,
        ACTAHRelationType.CERTIFIES,
    }
)


def is_critical(node: ACTAHNode, config: ModeSelectionConfig) -> bool:
    value = str(node.criticality or "").upper()
    return bool(
        node.is_hard
        or value in config.criticality_labels
        or node.node_type
        in {ACTAHNodeType.SAFETY_OBLIGATION, ACTAHNodeType.RELEASE_OBLIGATION}
    )


def resolve_target_node(graph: ACTAHGraph, target_id: str) -> ACTAHNode | None:
    direct = graph.node_map.get(target_id)
    if direct is not None:
        return direct
    matches = [item for item in graph.nodes if item.canonical_source_id == target_id]
    if len(matches) == 1:
        return matches[0]
    return None


def select_critical_targets(
    graph: ACTAHGraph, config: ModeSelectionConfig
) -> tuple[str, ...]:
    target_types = {
        ACTAHNodeType.ACTION,
        ACTAHNodeType.SAFETY_OBLIGATION,
        ACTAHNodeType.RELEASE_OBLIGATION,
    }
    return tuple(
        item.node_id
        for item in sorted(graph.nodes, key=lambda value: value.node_id)
        if (
            item.node_type in target_types
            or (
                item.node_type is ACTAHNodeType.ASSURANCE_CERTIFICATE
                and str(item.payload.get("certificate_type") or "") == "PLAN"
            )
        )
        and is_critical(item, config)
    )


def invalidated_node_ids(graph: ACTAHGraph) -> frozenset[str]:
    return frozenset(
        item.node_id for item in graph.nodes if item.status is AssuranceStatus.INVALID
    )


@dataclass(frozen=True, slots=True)
class ProofPathResult:
    paths: tuple[frozenset[str], ...]
    visited_node_ids: tuple[str, ...]
    traversal_count: int
    complete: bool


class GuaranteePathEnumerator:
    """Enumerate assurance support terms while preserving explicit AND/OR logic."""

    def __init__(
        self, graph: ACTAHGraph, config: ModeSelectionConfig | None = None
    ) -> None:
        self.graph = graph
        self.config = config or ModeSelectionConfig()
        self._memo: dict[str, tuple[frozenset[str], ...]] = {}
        self._visited: set[str] = set()
        self._traversals = 0
        self._complete = True

    @staticmethod
    def _minimal(terms: set[frozenset[str]]) -> set[frozenset[str]]:
        ordered = sorted(terms, key=lambda item: (len(item), tuple(sorted(item))))
        result: list[frozenset[str]] = []
        for term in ordered:
            if any(existing <= term for existing in result):
                continue
            result.append(term)
        return set(result)

    def _product(
        self,
        left: tuple[frozenset[str], ...],
        right: tuple[frozenset[str], ...],
    ) -> tuple[frozenset[str], ...]:
        combined = {a | b for a in left for b in right}
        if len(combined) > self.config.max_proof_paths_per_target:
            self._complete = False
            combined = set(
                sorted(combined, key=lambda item: (len(item), tuple(sorted(item))))[
                    : self.config.max_proof_paths_per_target
                ]
            )
        minimal = self._minimal(combined)
        return tuple(sorted(minimal, key=lambda item: (len(item), tuple(sorted(item)))))

    def _dependency_edges(self, node_id: str):
        incoming = [
            (edge, edge.source_node_ids)
            for edge in self.graph.incoming(node_id)
            if edge.relation_type in _GUARANTEE_RELATIONS
            and edge.relation_type is not ACTAHRelationType.DEPENDS_ON
        ]
        reverse_depends = [
            (edge, edge.target_node_ids)
            for edge in self.graph.outgoing(node_id)
            if edge.relation_type is ACTAHRelationType.DEPENDS_ON
        ]
        return sorted(
            (*incoming, *reverse_depends), key=lambda item: item[0].hyperedge_id
        )

    def _walk(
        self, node_id: str, *, depth: int, stack: frozenset[str]
    ) -> tuple[frozenset[str], ...]:
        if node_id in self._memo:
            return self._memo[node_id]
        self._visited.add(node_id)
        self._traversals += 1
        if depth > self.config.max_graph_depth or node_id in stack:
            self._complete = False
            return (frozenset({node_id}),)
        edges = self._dependency_edges(node_id)
        if not edges:
            result = (frozenset({node_id}),)
            self._memo[node_id] = result
            return result

        required_terms: tuple[frozenset[str], ...] = (frozenset({node_id}),)
        for edge, dependency_nodes in edges:
            member_terms = [
                self._walk(
                    source_id,
                    depth=depth + 1,
                    stack=stack | frozenset({node_id}),
                )
                for source_id in sorted(dependency_nodes)
            ]
            if edge.logical_operator is LogicalOperator.OR:
                edge_terms = tuple(
                    sorted(
                        {item for family in member_terms for item in family},
                        key=lambda item: (len(item), tuple(sorted(item))),
                    )
                )
            elif (
                edge.logical_operator is LogicalOperator.THRESHOLD
                and edge.threshold_spec is not None
                and edge.threshold_spec.minimum_count is not None
            ):
                k = edge.threshold_spec.minimum_count
                threshold_terms: set[frozenset[str]] = set()
                for chosen in combinations(member_terms, k):
                    family_terms: tuple[frozenset[str], ...] = (frozenset(),)
                    for family in chosen:
                        family_terms = self._product(family_terms, family)
                    threshold_terms.update(family_terms)
                edge_terms = tuple(
                    sorted(
                        self._minimal(threshold_terms),
                        key=lambda item: (len(item), tuple(sorted(item))),
                    )
                )
            else:
                if edge.logical_operator is LogicalOperator.THRESHOLD:
                    # Numeric thresholds lack a finite Boolean k-of-n projection.
                    self._complete = False
                edge_terms: tuple[frozenset[str], ...] = (frozenset(),)
                for family in member_terms:
                    edge_terms = self._product(edge_terms, family)
            required_terms = self._product(required_terms, edge_terms)
        self._memo[node_id] = required_terms
        return required_terms

    def enumerate(self, target_node_id: str) -> ProofPathResult:
        terms = self._walk(target_node_id, depth=0, stack=frozenset())
        paths = tuple(
            sorted(
                {term - frozenset({target_node_id}) for term in terms if term},
                key=lambda item: (len(item), tuple(sorted(item))),
            )
        )
        return ProofPathResult(
            paths=paths,
            visited_node_ids=tuple(sorted(self._visited)),
            traversal_count=self._traversals,
            complete=self._complete,
        )


__all__ = [
    "GuaranteePathEnumerator",
    "ProofPathResult",
    "invalidated_node_ids",
    "is_critical",
    "resolve_target_node",
    "select_critical_targets",
]
