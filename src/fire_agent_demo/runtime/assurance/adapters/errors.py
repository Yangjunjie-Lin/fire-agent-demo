"""Typed failures for the Prompt 3 assurance compilation boundary."""


class AssuranceAdapterError(ValueError):
    """Base error for deterministic normalization/compilation failures."""


class NormalizationError(AssuranceAdapterError):
    """The runtime result cannot be represented without inventing facts."""


class CatalogViolationError(NormalizationError):
    """A selected executable action is outside the canonical catalog."""


class PlanOrderingError(NormalizationError):
    """A plan dependency/order reference is invalid or cyclic."""


class DependencyCompilationError(AssuranceAdapterError):
    """Explicit dependency records are structurally invalid."""


class CompilationPersistenceError(AssuranceAdapterError):
    """The initial assurance bundle could not be persisted transactionally."""


__all__ = [
    "AssuranceAdapterError",
    "CatalogViolationError",
    "CompilationPersistenceError",
    "DependencyCompilationError",
    "NormalizationError",
    "PlanOrderingError",
]
