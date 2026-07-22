"""Canonical A-CHAM orchestration facade over existing assurance modules."""

from .certificate_authority import (
    CertificateAuthorityService,
    certificate_lifecycle_status,
)
from .contracts import (
    AChamRuntimeContext,
    AChamTransitionResult,
    AssuranceAuthority,
    CertificateLifecycleStatus,
    RepairAcceptanceStatus,
    TransitionStatus,
    TransitionTraceEntry,
)
from .engine import AChamEngine
from .invariants import (
    StalePlanInvariantCheck,
    assert_no_stale_plan_persistence,
    check_no_stale_plan_persistence,
    critical_assurance_lost,
)

__all__ = [
    "AChamEngine",
    "AChamRuntimeContext",
    "AChamTransitionResult",
    "AssuranceAuthority",
    "CertificateAuthorityService",
    "CertificateLifecycleStatus",
    "RepairAcceptanceStatus",
    "StalePlanInvariantCheck",
    "TransitionStatus",
    "TransitionTraceEntry",
    "assert_no_stale_plan_persistence",
    "certificate_lifecycle_status",
    "check_no_stale_plan_persistence",
    "critical_assurance_lost",
]
