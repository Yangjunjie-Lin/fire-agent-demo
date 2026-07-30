"""Canonical A-CHAM deterministic Dependency Compiler."""

from .compiler import DependencyCompilationResult, DependencyCompiler
from .config import DependencyCompilerConfig
from .contracts import (
    AUDIT_MANIFEST_SCHEMA_VERSION,
    CANDIDATE_SCHEMA_VERSION,
    COMPILER_NAME,
    COMPILER_VERSION,
    COMPILATION_RECORD_SCHEMA_VERSION,
    COMPLETENESS_SCHEMA_VERSION,
    DependencyCandidate,
    DependencyCompilationAuditManifest,
    DependencyCompilationRecord,
    DependencyCompletenessReport,
    DependencyExpectation,
    DependencySourceBundle,
    LogicalGroupRecord,
)
from .enums import (
    CandidateStatus,
    CompilationStatus,
    CompilerErrorType,
    DependencyCriticality,
    SourceClassification,
    TemporalValidationStatus,
)
from .source_bundle import build_dependency_source_bundle
from .service import DependencyCompilationClosureResult, DependencyCompilationService


__all__ = [
    "AUDIT_MANIFEST_SCHEMA_VERSION",
    "CANDIDATE_SCHEMA_VERSION",
    "COMPILER_NAME",
    "COMPILER_VERSION",
    "COMPILATION_RECORD_SCHEMA_VERSION",
    "COMPLETENESS_SCHEMA_VERSION",
    "CandidateStatus",
    "CompilationStatus",
    "CompilerErrorType",
    "DependencyCandidate",
    "DependencyCompilationAuditManifest",
    "DependencyCompilationClosureResult",
    "DependencyCompilationRecord",
    "DependencyCompilationResult",
    "DependencyCompiler",
    "DependencyCompilerConfig",
    "DependencyCompilationService",
    "DependencyCompletenessReport",
    "DependencyCriticality",
    "DependencyExpectation",
    "DependencySourceBundle",
    "LogicalGroupRecord",
    "SourceClassification",
    "TemporalValidationStatus",
    "build_dependency_source_bundle",
]
