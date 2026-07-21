"""Errors raised by the ACTAH representation boundary."""

from __future__ import annotations


class ACTAHError(ValueError):
    """Base error for invalid ACTAH contracts or graph operations."""


class ACTAHContractError(ACTAHError):
    """A node, hyperedge, or graph payload is structurally invalid."""


class ACTAHValidationError(ACTAHError):
    """A graph violates a deterministic semantic invariant."""


class ACTAHPersistenceError(ACTAHError):
    """A persisted graph snapshot is missing or corrupted."""


__all__ = [
    "ACTAHContractError",
    "ACTAHError",
    "ACTAHPersistenceError",
    "ACTAHValidationError",
]
