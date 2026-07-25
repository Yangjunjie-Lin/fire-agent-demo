"""Fail-closed errors for the Proof-Commitment Frontier foundation."""


class PCFError(ValueError):
    """Base error for deterministic PCF processing."""


class PCFContractError(PCFError):
    """A PCF data contract is malformed or semantically incomplete."""


class PCFLifecycleError(PCFError):
    """A commitment lifecycle transition is not in the closed transition table."""


class PCFNotCompiledError(PCFError):
    """Compilation was requested without an explicit frontier selection."""


__all__ = ["PCFContractError", "PCFError", "PCFLifecycleError", "PCFNotCompiledError"]
