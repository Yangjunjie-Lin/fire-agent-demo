"""Strict JSON round-trip helpers for v13 contracts."""

from __future__ import annotations

import json
from typing import Any, Callable, TypeVar

from .canonical import ProofCommitmentFrontier
from .commitments import ProofCommitment
from .errors import PCFContractError
from .history import FullCertificationHistory


T = TypeVar("T")


def _load(value: str) -> dict[str, Any]:
    try:
        payload = json.loads(value)
    except json.JSONDecodeError as exc:
        raise PCFContractError("invalid JSON") from exc
    if not isinstance(payload, dict):
        raise PCFContractError("JSON root must be an object")
    return payload


def from_json(value: str, loader: Callable[[dict[str, Any]], T]) -> T:
    return loader(_load(value))


def history_from_json(value: str) -> FullCertificationHistory:
    return from_json(value, FullCertificationHistory.from_dict)


def commitment_from_json(value: str) -> ProofCommitment:
    return from_json(value, ProofCommitment.from_dict)


def frontier_from_json(value: str) -> ProofCommitmentFrontier:
    return from_json(value, ProofCommitmentFrontier.from_dict)


__all__ = ["commitment_from_json", "frontier_from_json", "from_json", "history_from_json"]
