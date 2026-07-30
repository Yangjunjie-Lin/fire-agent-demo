"""Canonical, versioned A-CHAM persistence contracts.

These contracts are deliberately independent of runtime model clients and database
connections.  The package is an explicit research persistence boundary; importing
it does not enable persistence or alter the default pipeline.
"""

from .certificate import (
    ASSURANCE_CERTIFICATE_SCHEMA_VERSION,
    CERTIFICATE_TYPES,
    CERTIFICATE_VERIFICATION_STATUSES,
    RELEASE_ELIGIBILITY_STATUSES,
    AssuranceCertificate,
)
from .common import (
    ContractValidationError,
    canonical_json,
    stable_hash,
    stable_record_hash,
    utc_iso,
)
from .dependency import (
    CACHE_STATUSES,
    CERTIFICATE_DEPENDENCY_SCHEMA_VERSION,
    DEPENDENCY_SCHEMA_VERSION,
    DEPENDENCY_STATUSES,
    DEPENDENCY_TYPES,
    LOGICAL_OPERATORS,
    PROPAGATION_POLICIES,
    RELATION_TYPES,
    REVIEW_STATUSES,
    VALIDATION_STATUSES,
    VERIFICATION_CACHE_SCHEMA_VERSION,
    CertificateDependency,
    PlanDependency,
    VerificationCacheEntry,
)
from .events import (
    ASSURANCE_EVENT_SCHEMA_VERSION,
    ASSURANCE_EVENT_TYPES,
    STATE_EVENT_SCHEMA_VERSION,
    AssuranceEvent,
    StateEvent,
)
from .plan import (
    PLAN_VERSION_SCHEMA_VERSION,
    PLAN_VERSION_SCHEMA_VERSION_V2,
    PLANNING_MODES,
    RELEASE_STATUSES,
    VERIFICATION_STATUSES,
    PlanVersion,
)
from .normalized import (
    DEPENDENCY_CATEGORY_NAMES,
    DEPENDENCY_COMPILATION_REPORT_SCHEMA_VERSION,
    DEPENDENCY_COMPILATION_STATUSES,
    NORMALIZATION_STATUSES,
    NORMALIZED_RUNTIME_SCHEMA_VERSION,
    DependencyCompilationReport,
    NormalizedAssuranceRuntimeResult,
)
from .state import (
    COMPLETENESS_STATUSES,
    STATE_DELTA_SCHEMA_VERSION,
    STATE_SNAPSHOT_SCHEMA_VERSION,
    StateDelta,
    StateSnapshot,
)

__all__ = [
    "ASSURANCE_EVENT_SCHEMA_VERSION",
    "ASSURANCE_EVENT_TYPES",
    "ASSURANCE_CERTIFICATE_SCHEMA_VERSION",
    "CACHE_STATUSES",
    "CERTIFICATE_DEPENDENCY_SCHEMA_VERSION",
    "CERTIFICATE_TYPES",
    "CERTIFICATE_VERIFICATION_STATUSES",
    "COMPLETENESS_STATUSES",
    "ContractValidationError",
    "DEPENDENCY_SCHEMA_VERSION",
    "DEPENDENCY_CATEGORY_NAMES",
    "DEPENDENCY_COMPILATION_REPORT_SCHEMA_VERSION",
    "DEPENDENCY_COMPILATION_STATUSES",
    "DEPENDENCY_STATUSES",
    "DEPENDENCY_TYPES",
    "LOGICAL_OPERATORS",
    "NORMALIZATION_STATUSES",
    "NORMALIZED_RUNTIME_SCHEMA_VERSION",
    "PLAN_VERSION_SCHEMA_VERSION",
    "PLAN_VERSION_SCHEMA_VERSION_V2",
    "PLANNING_MODES",
    "PROPAGATION_POLICIES",
    "RELEASE_ELIGIBILITY_STATUSES",
    "RELEASE_STATUSES",
    "RELATION_TYPES",
    "REVIEW_STATUSES",
    "STATE_EVENT_SCHEMA_VERSION",
    "STATE_DELTA_SCHEMA_VERSION",
    "STATE_SNAPSHOT_SCHEMA_VERSION",
    "VALIDATION_STATUSES",
    "VERIFICATION_CACHE_SCHEMA_VERSION",
    "VERIFICATION_STATUSES",
    "AssuranceCertificate",
    "AssuranceEvent",
    "CertificateDependency",
    "DependencyCompilationReport",
    "NormalizedAssuranceRuntimeResult",
    "PlanDependency",
    "PlanVersion",
    "StateDelta",
    "StateEvent",
    "StateSnapshot",
    "VerificationCacheEntry",
    "canonical_json",
    "stable_hash",
    "stable_record_hash",
    "utc_iso",
]
