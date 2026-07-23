"""Canonical deterministic A-CHAM invalidation package."""

from .admission import EventAdmissionService
from .config import ENGINE_NAME, ENGINE_VERSION, InvalidationConfig
from .contracts import (
    AssuranceChangeEvent,
    CertificateRevocationRecord,
    DirectInvalidationResult,
    EventAdmissionResult,
    InvalidationObjectChangeRecord,
    InvalidationPropagationResult,
    InvalidationRunRecord,
    LogicalEvaluationResult,
)
from .counterexamples import persist_counterexample
from .differential import DifferentialResult, compare_incremental_to_full
from .engine import InvalidationPropagationEngine
from .enums import (
    AssuranceChangeEventType,
    CertificateDisposition,
    EventAdmissionStatus,
    PropagationStatus,
)
from .events import build_change_event, change_event_from_state_event
from .logic import LogicalGroupEvaluator
from .mapper import DirectInvalidationMapper
from .metrics import InvalidationMetrics, aggregate_metrics
from .oracle import FullVerificationResult, run_full_assurance_reverification
from .revocation import CertificateRevocationService
from .service import (
    InvalidationPersistenceError,
    InvalidationPersistenceResult,
    InvalidationService,
)


__all__ = [
    "ENGINE_NAME",
    "ENGINE_VERSION",
    "AssuranceChangeEvent",
    "AssuranceChangeEventType",
    "CertificateDisposition",
    "CertificateRevocationRecord",
    "CertificateRevocationService",
    "DifferentialResult",
    "DirectInvalidationMapper",
    "DirectInvalidationResult",
    "EventAdmissionResult",
    "EventAdmissionService",
    "EventAdmissionStatus",
    "FullVerificationResult",
    "InvalidationConfig",
    "InvalidationMetrics",
    "InvalidationObjectChangeRecord",
    "InvalidationPersistenceError",
    "InvalidationPersistenceResult",
    "InvalidationPropagationEngine",
    "InvalidationPropagationResult",
    "InvalidationRunRecord",
    "InvalidationService",
    "LogicalEvaluationResult",
    "LogicalGroupEvaluator",
    "PropagationStatus",
    "build_change_event",
    "change_event_from_state_event",
    "aggregate_metrics",
    "compare_incremental_to_full",
    "persist_counterexample",
    "run_full_assurance_reverification",
]
