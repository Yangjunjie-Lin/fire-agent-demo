"""Persist differential mismatches as durable, replayable JSON fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..contracts import AssuranceCertificate, PlanVersion
from ..contracts.common import stable_hash
from ..graph import ACTAHGraph
from .contracts import InvalidationPropagationResult
from .differential import DifferentialResult
from .oracle import FullVerificationResult


def persist_counterexample(
    directory: str | Path,
    *,
    incremental: InvalidationPropagationResult,
    full: FullVerificationResult,
    differential: DifferentialResult,
    graph_before: ACTAHGraph,
    plan_version: PlanVersion,
    certificates: tuple[AssuranceCertificate, ...],
    engine_version: str,
    config_hash: str,
) -> Path | None:
    if differential.incremental_full_agreement:
        return None
    payload: dict[str, Any] = {
        "schema_version": "a-cham-invalidation-counterexample-v1",
        "event": incremental.event.to_dict(),
        "graph_before": graph_before.to_dict(),
        "graph_after": incremental.graph_after.to_dict(),
        "plan_version": plan_version.to_dict(),
        "certificates": [item.to_dict() for item in certificates],
        "incremental_result": incremental.to_dict(),
        "full_result": full.to_dict(),
        "difference": differential.to_dict(),
        "engine_version": engine_version,
        "config_hash": config_hash,
    }
    counterexample_id = f"ICEX_{stable_hash(payload)[:24].upper()}"
    payload["counterexample_id"] = counterexample_id
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    target = root / f"{counterexample_id}.json"
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return target


__all__ = ["persist_counterexample"]
