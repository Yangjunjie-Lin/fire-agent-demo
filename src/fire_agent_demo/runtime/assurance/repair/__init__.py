"""Prompt 8 Minimum Assurance Restoration, offline and fail closed."""

from .candidate_generation import (
    DisabledLLMCandidateProposer,
    FakeLLMCandidateProposer,
    LLMCandidateProposer,
    LLMCandidateRequest,
)
from .config import (
    EXACT_SOLVER_NAME,
    EXACT_SOLVER_VERSION,
    SCALABLE_SOLVER_NAME,
    SCALABLE_SOLVER_VERSION,
    ExactSolverConfig,
    MARPConfig,
    ScalableSolverConfig,
)
from .constraints import CompiledConstraintSet, ConstraintCheck, MARPConstraintCompiler
from .contracts import *  # noqa: F403
from .counterexamples import persist_repair_counterexample
from .evaluation import MethodComparison, compare_methods
from .exact_solver import ExactMARPSolver, ExactSolverResult, MARPExactSolver
from .lifecycle import RepairLifecycleArtifacts, compile_repair_lifecycle
from .metrics import RepairEvaluator, RepairMetricReport, optimality_gap
from .persistence import RepairPersistenceError, RepairPersistenceService
from .problem import MARPProblemCompiler, compile_marp_problem
from .scalable_solver import (
    AffectedSubgraph,
    AffectedSubgraphPruner,
    MARPScalableSolver,
    ScalableMARPSolver,
    ScalableSolverResult,
    filter_candidate_actions,
)
from .service import MARPRepairService, RepairExecution
from .verification import (
    CandidateVerificationPipeline,
    CandidateVerificationResult,
    RepairVerificationContext,
)

__all__ = [
    "AffectedSubgraph",
    "AffectedSubgraphPruner",
    "CandidateVerificationPipeline",
    "CandidateVerificationResult",
    "CompiledConstraintSet",
    "ConstraintCheck",
    "DisabledLLMCandidateProposer",
    "EXACT_SOLVER_NAME",
    "EXACT_SOLVER_VERSION",
    "ExactMARPSolver",
    "ExactSolverConfig",
    "ExactSolverResult",
    "FakeLLMCandidateProposer",
    "LLMCandidateProposer",
    "LLMCandidateRequest",
    "MARPConfig",
    "MARPConstraintCompiler",
    "MARPExactSolver",
    "MARPProblemCompiler",
    "MARPRepairService",
    "MARPScalableSolver",
    "MethodComparison",
    "RepairEvaluator",
    "RepairExecution",
    "RepairLifecycleArtifacts",
    "RepairMetricReport",
    "RepairPersistenceError",
    "RepairPersistenceService",
    "RepairVerificationContext",
    "SCALABLE_SOLVER_NAME",
    "SCALABLE_SOLVER_VERSION",
    "ScalableMARPSolver",
    "ScalableSolverConfig",
    "ScalableSolverResult",
    "compare_methods",
    "compile_marp_problem",
    "compile_repair_lifecycle",
    "filter_candidate_actions",
    "optimality_gap",
    "persist_repair_counterexample",
]
