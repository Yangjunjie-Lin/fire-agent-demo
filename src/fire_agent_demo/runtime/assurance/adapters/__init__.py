"""Offline adapters from existing runtime-shaped dictionaries to A-CHAM contracts."""

from .existing_results import (
    build_assurance_certificate_from_existing_verification,
    build_certificate_dependencies,
    build_plan_dependencies_from_existing_result,
    build_plan_version_from_existing_result,
    build_state_delta,
    build_state_event,
    build_state_snapshot_from_current_state,
)
from .certificate_adapter import compile_initial_assurance_certificates
from .dependency_adapter import (
    compile_explicit_plan_dependencies,
    validate_dependency_logical_groups,
)
from .errors import (
    AssuranceAdapterError,
    CatalogViolationError,
    CompilationPersistenceError,
    DependencyCompilationError,
    NormalizationError,
    PlanOrderingError,
)
from .plan_adapter import compile_plan_version
from .runtime_input import normalize_runtime_result
from .service import (
    InitialAssuranceCompilationResult,
    InitialAssuranceCompilationService,
)

__all__ = [
    "build_assurance_certificate_from_existing_verification",
    "build_certificate_dependencies",
    "build_plan_dependencies_from_existing_result",
    "build_plan_version_from_existing_result",
    "build_state_delta",
    "build_state_event",
    "build_state_snapshot_from_current_state",
    "compile_initial_assurance_certificates",
    "compile_explicit_plan_dependencies",
    "compile_plan_version",
    "normalize_runtime_result",
    "validate_dependency_logical_groups",
    "AssuranceAdapterError",
    "CatalogViolationError",
    "CompilationPersistenceError",
    "DependencyCompilationError",
    "NormalizationError",
    "PlanOrderingError",
    "InitialAssuranceCompilationResult",
    "InitialAssuranceCompilationService",
]
