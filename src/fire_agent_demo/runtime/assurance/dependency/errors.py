"""Dependency compiler failures with stable audit reason codes."""


class DependencyCompilerError(ValueError):
    """Base deterministic compiler error."""


class CandidateValidationError(DependencyCompilerError):
    """Raised when a candidate Contract itself is malformed."""


class DependencyPersistenceError(DependencyCompilerError):
    """Raised when an offline compilation unit cannot be persisted safely."""


__all__ = [
    "CandidateValidationError",
    "DependencyCompilerError",
    "DependencyPersistenceError",
]
