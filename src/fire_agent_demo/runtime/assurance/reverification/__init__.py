"""Canonical offline Prompt 9 selective re-verification package."""

from .authority import ExistingAuthorityAdapter
from .cache import (
    CACHE_ENTRY_VERSION,
    VerificationCache,
    build_verification_cache_key,
    make_cache_entry,
)
from .certificate_issuer import DerivedCertificateIssuer
from .contracts import (
    AssuranceBundle,
    AssuranceSemanticDiff,
    AuthorityVerificationResult,
    CacheLookupResult,
    CertificateReuseDecision,
    EquivalenceResult,
    FullVerificationResult,
    IncrementalVerificationResult,
    ReuseConditionCheck,
    ReverificationRunRecord,
    ReverificationScope,
    VerificationCacheKey,
    VerificationDependencyClosure,
)
from .dependency_closure import VerificationDependencyClosureAnalyzer
from .equivalence import IncrementalFullEquivalenceChecker
from .enums import (
    CacheEntryState,
    ChangeCategory,
    ReuseDecision,
    ReuseType,
    ReverificationErrorType,
    VerificationVerdict,
)
from .executor import (
    EXECUTOR_NAME,
    EXECUTOR_VERSION,
    SelectiveExecution,
    SelectiveReverificationExecutor,
)
from .oracle import FullVerificationOracle, ORACLE_NAME, ORACLE_VERSION
from .persistence import (
    ReverificationPersistenceError,
    ReverificationPersistenceService,
)
from .reuse_policy import (
    REUSE_POLICY_NAME,
    REUSE_POLICY_VERSION,
    StrictCertificateReusePolicy,
)
from .scope import ReverificationScopeClassifier
from .semantic_diff import AssuranceSemanticDiffAnalyzer
from .service import (
    SELECTOR_VERSION,
    ReverificationOutcome,
    SelectiveReverificationService,
)

__all__ = [
    "AssuranceSemanticDiffAnalyzer",
    "AssuranceBundle",
    "AssuranceSemanticDiff",
    "AuthorityVerificationResult",
    "CacheLookupResult",
    "CertificateReuseDecision",
    "EquivalenceResult",
    "FullVerificationResult",
    "IncrementalVerificationResult",
    "ReuseConditionCheck",
    "ReverificationRunRecord",
    "ReverificationScope",
    "VerificationCacheKey",
    "VerificationDependencyClosure",
    "CACHE_ENTRY_VERSION",
    "DerivedCertificateIssuer",
    "EXECUTOR_NAME",
    "EXECUTOR_VERSION",
    "ExistingAuthorityAdapter",
    "FullVerificationOracle",
    "IncrementalFullEquivalenceChecker",
    "ORACLE_NAME",
    "ORACLE_VERSION",
    "REUSE_POLICY_NAME",
    "REUSE_POLICY_VERSION",
    "ReverificationOutcome",
    "ReverificationPersistenceError",
    "ReverificationPersistenceService",
    "ReverificationScopeClassifier",
    "SELECTOR_VERSION",
    "SelectiveExecution",
    "SelectiveReverificationExecutor",
    "SelectiveReverificationService",
    "StrictCertificateReusePolicy",
    "VerificationCache",
    "VerificationDependencyClosureAnalyzer",
    "build_verification_cache_key",
    "make_cache_entry",
    "CacheEntryState",
    "ChangeCategory",
    "ReuseDecision",
    "ReuseType",
    "ReverificationErrorType",
    "VerificationVerdict",
]
