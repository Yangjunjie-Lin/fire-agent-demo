"""ACTAH representation, validation, and structural query API."""

from .builder import ACTAHBuilder
from .enums import (
    ACTAHNodeType,
    ACTAHRelationType,
    AssuranceStatus,
    AuthorityLevel,
    GraphCompletenessStatus,
    LogicalOperator,
    ThresholdOperator,
)
from .errors import (
    ACTAHContractError,
    ACTAHError,
    ACTAHPersistenceError,
    ACTAHValidationError,
)
from .fingerprint import actah_fingerprint_projection, compute_actah_fingerprint
from .graph import (
    ACTAHCompletenessReport,
    ACTAHGraph,
    GRAPH_SCHEMA_VERSION,
    GRAPH_VERSION,
)
from .hyperedge import ACTAHHyperedge, HYPEREDGE_SCHEMA_VERSION, stable_hyperedge_id
from .logic import evaluate_four_valued_logic, safety_release_permitted
from .node import ACTAHNode, ACTAHProvenance, NODE_SCHEMA_VERSION, stable_node_id
from .queries import (
    get_action_dependencies,
    get_blocking_edges,
    get_certificate_dependencies,
    get_conflicted_objects,
    get_expired_objects,
    get_logical_groups,
    get_nodes_by_status,
    get_plan_dependency_subgraph,
    get_plan_step_dependencies,
    get_supporting_paths,
    get_unknown_hard_dependencies,
)
from .semantics import (
    RELATION_COMPATIBILITY,
    RelationCompatibility,
    ThresholdSpec,
    is_expired,
    is_temporally_valid,
    is_version_compatible,
    logical_operator_is_compatible,
    overlaps_interval,
    relation_is_compatible,
)
from .serialization import (
    graph_from_json,
    graph_to_dot,
    graph_to_json,
    graph_to_mermaid,
)
from .validator import ACTAHValidationReport, ValidationIssue, validate_actah_graph

__all__ = [
    "ACTAHBuilder",
    "ACTAHCompletenessReport",
    "ACTAHContractError",
    "ACTAHError",
    "ACTAHGraph",
    "ACTAHHyperedge",
    "ACTAHNode",
    "ACTAHNodeType",
    "ACTAHPersistenceError",
    "ACTAHProvenance",
    "ACTAHRelationType",
    "ACTAHValidationError",
    "ACTAHValidationReport",
    "AssuranceStatus",
    "AuthorityLevel",
    "GRAPH_SCHEMA_VERSION",
    "GRAPH_VERSION",
    "GraphCompletenessStatus",
    "HYPEREDGE_SCHEMA_VERSION",
    "LogicalOperator",
    "NODE_SCHEMA_VERSION",
    "RELATION_COMPATIBILITY",
    "RelationCompatibility",
    "ThresholdOperator",
    "ThresholdSpec",
    "ValidationIssue",
    "actah_fingerprint_projection",
    "compute_actah_fingerprint",
    "evaluate_four_valued_logic",
    "get_action_dependencies",
    "get_blocking_edges",
    "get_certificate_dependencies",
    "get_conflicted_objects",
    "get_expired_objects",
    "get_logical_groups",
    "get_nodes_by_status",
    "get_plan_dependency_subgraph",
    "get_plan_step_dependencies",
    "get_supporting_paths",
    "get_unknown_hard_dependencies",
    "graph_from_json",
    "graph_to_dot",
    "graph_to_json",
    "graph_to_mermaid",
    "is_expired",
    "is_temporally_valid",
    "is_version_compatible",
    "logical_operator_is_compatible",
    "overlaps_interval",
    "relation_is_compatible",
    "safety_release_permitted",
    "stable_hyperedge_id",
    "stable_node_id",
    "validate_actah_graph",
]
