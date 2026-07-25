"""Fail-closed errors for the isolated CCCS reference semantics."""


class CCCSError(ValueError):
    """Base class for finite semantic-model errors."""


class ContextContractError(CCCSError):
    """A source context is structurally invalid."""


class ContextTypeError(CCCSError):
    """A source context violates typed linear-resource semantics."""


class CertificateContractError(CCCSError):
    """A concrete certificate or feature program is invalid."""


class OpenProductError(CCCSError):
    """The open product is ambiguous or not closed under its transitions."""


class OracleMismatchError(CCCSError):
    """The optimized semantics differs from the independent bounded oracle."""


__all__ = [
    "CCCSError",
    "CertificateContractError",
    "ContextContractError",
    "ContextTypeError",
    "OpenProductError",
    "OracleMismatchError",
]

