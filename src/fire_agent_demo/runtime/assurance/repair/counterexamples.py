"""Append-only replay artifacts for unsafe or mismatching repairs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from ..contracts.common import canonical_json, stable_hash


def persist_repair_counterexample(directory: Path, payload: Mapping[str, Any]) -> Path:
    required = {
        "marp_problem",
        "original_plan",
        "mode_decision",
        "actah",
        "constraints",
        "candidate_solution",
        "oracle_solution",
        "verification_result",
        "difference",
        "solver_version",
        "config_hash",
    }
    missing = required - set(payload)
    if missing:
        raise ValueError(f"counterexample missing fields: {sorted(missing)}")
    normalized = json.loads(canonical_json(dict(payload)))
    identifier = str(
        normalized.get("counterexample_id")
        or f"REPAIR_CEX_{stable_hash(normalized)[:24].upper()}"
    )
    normalized["counterexample_id"] = identifier
    path = directory / f"{identifier}.json"
    directory.mkdir(parents=True, exist_ok=True)
    content = (
        json.dumps(normalized, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )
    if path.exists():
        if path.read_text(encoding="utf-8") != content:
            raise ValueError("counterexample identity collision")
        return path
    path.write_text(content, encoding="utf-8")
    return path


__all__ = ["persist_repair_counterexample"]
