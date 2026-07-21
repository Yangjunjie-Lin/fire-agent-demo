"""Canonical deterministic dependency extractors."""

from .action_catalog import ActionCatalogExtractor
from .escp_support import ESCPSupportExtractor
from .evidence_registry import EvidenceRegistryExtractor
from .hitl import HITLExtractor
from .plan_structure import PlanStructureExtractor
from .preconditions import PreconditionsExtractor
from .release_policy import ReleasePolicyExtractor
from .resource_versions import ResourceVersionExtractor
from .rule_registry import RuleRegistryExtractor
from .state_snapshot import StateSnapshotExtractor


DETERMINISTIC_EXTRACTORS = (
    ActionCatalogExtractor(),
    PreconditionsExtractor(),
    ESCPSupportExtractor(),
    RuleRegistryExtractor(),
    EvidenceRegistryExtractor(),
    StateSnapshotExtractor(),
    HITLExtractor(),
    ResourceVersionExtractor(),
    ReleasePolicyExtractor(),
    PlanStructureExtractor(),
)

__all__ = [
    "DETERMINISTIC_EXTRACTORS",
    "ActionCatalogExtractor",
    "ESCPSupportExtractor",
    "EvidenceRegistryExtractor",
    "HITLExtractor",
    "PlanStructureExtractor",
    "PreconditionsExtractor",
    "ReleasePolicyExtractor",
    "ResourceVersionExtractor",
    "RuleRegistryExtractor",
    "StateSnapshotExtractor",
]
