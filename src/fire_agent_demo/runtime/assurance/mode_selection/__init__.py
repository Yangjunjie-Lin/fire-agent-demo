"""Canonical deterministic A-CHAM Prompt 7 assurance mode selection."""

from .alternatives import AlternativeSupportAnalyzer, compute_alternative_support_paths
from .assumptions import GlobalAssumptionAnalyzer
from .baselines import (
    BlockOnAnyCriticalBaseline,
    FullReplanAlwaysBaseline,
    LocalByScopeBaseline,
    ThresholdRouterBaseline,
)
from .config import SELECTOR_NAME, SELECTOR_VERSION, ModeSelectionConfig
from .contracts import *  # noqa: F403
from .counterexamples import persist_mode_counterexample
from .cuts import AssuranceCutAnalyzer, compute_critical_assurance_cuts
from .dominators import AssuranceDominatorAnalyzer, compute_assurance_dominators
from .enums import (
    AnalysisMethod,
    AssumptionStatus,
    AssuranceResponseMode,
    DecisionStatus,
    FeasibilityStatus,
)
from .evaluation import *  # noqa: F403
from .feasibility import LocalRepairFeasibilityAnalyzer
from .impact import ImpactFeatureExtractor
from .invariants import HardInvariantAnalyzer, HardInvariantContext
from .pipeline import AssuranceModeAnalysisPipeline, ModeSelectionAnalysisBundle
from .projection import AssuranceProofProjection, build_assurance_proof_projection
from .segments import AffectedSegmentDecomposer
from .selector import AssuranceModeSelector
from .service import (
    ModeSelectionPersistenceError,
    ModeSelectionPersistenceResult,
    ModeSelectionService,
)

__all__ = [
    "AffectedSegmentDecomposer",
    "AnalysisMethod",
    "AlternativeSupportAnalyzer",
    "AssumptionStatus",
    "AssuranceCutAnalyzer",
    "AssuranceDominatorAnalyzer",
    "AssuranceModeAnalysisPipeline",
    "AssuranceModeSelector",
    "AssuranceProofProjection",
    "AssuranceResponseMode",
    "BlockOnAnyCriticalBaseline",
    "FullReplanAlwaysBaseline",
    "DecisionStatus",
    "FeasibilityStatus",
    "GlobalAssumptionAnalyzer",
    "HardInvariantAnalyzer",
    "HardInvariantContext",
    "ImpactFeatureExtractor",
    "LocalByScopeBaseline",
    "LocalRepairFeasibilityAnalyzer",
    "ModeSelectionAnalysisBundle",
    "ModeSelectionConfig",
    "ModeSelectionPersistenceError",
    "ModeSelectionPersistenceResult",
    "ModeSelectionService",
    "SELECTOR_NAME",
    "SELECTOR_VERSION",
    "ThresholdRouterBaseline",
    "build_assurance_proof_projection",
    "compute_alternative_support_paths",
    "compute_assurance_dominators",
    "compute_critical_assurance_cuts",
    "persist_mode_counterexample",
]
