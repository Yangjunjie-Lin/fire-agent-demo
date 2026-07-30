"""Canonical ACTAH JSON and read-only visualization exports."""

from __future__ import annotations

from .graph import ACTAHGraph


def graph_to_json(graph: ACTAHGraph) -> str:
    return graph.to_json()


def graph_from_json(value: str) -> ACTAHGraph:
    return ACTAHGraph.from_json(value)


def graph_to_mermaid(graph: ACTAHGraph) -> str:
    lines = ["flowchart LR"]
    for node in sorted(graph.nodes, key=lambda item: item.node_id):
        label = f"{node.node_type.value}\\n{node.canonical_source_id or node.node_id}\\n{node.status.value}"
        lines.append(f'    {node.node_id}["{label}"]')
    for edge in sorted(graph.hyperedges, key=lambda item: item.hyperedge_id):
        group = (
            f"/{edge.logical_operator.value}"
            if edge.logical_operator.value != "NONE"
            else ""
        )
        label = f"{edge.relation_type.value}{group} [{edge.status.value}]"
        for source in edge.source_node_ids:
            for target in edge.target_node_ids:
                lines.append(f'    {source} -->|"{label}"| {target}')
    return "\n".join(lines) + "\n"


def graph_to_dot(graph: ACTAHGraph) -> str:
    lines = ["digraph ACTAH {", "  rankdir=LR;"]
    for node in sorted(graph.nodes, key=lambda item: item.node_id):
        label = f"{node.node_type.value}\\n{node.canonical_source_id or node.node_id}\\n{node.status.value}"
        lines.append(f'  "{node.node_id}" [label="{label}"];')
    for edge in sorted(graph.hyperedges, key=lambda item: item.hyperedge_id):
        group = (
            f"/{edge.logical_operator.value}"
            if edge.logical_operator.value != "NONE"
            else ""
        )
        label = f"{edge.relation_type.value}{group} [{edge.status.value}]"
        for source in edge.source_node_ids:
            for target in edge.target_node_ids:
                lines.append(f'  "{source}" -> "{target}" [label="{label}"];')
    lines.append("}")
    return "\n".join(lines) + "\n"


__all__ = ["graph_from_json", "graph_to_dot", "graph_to_json", "graph_to_mermaid"]
