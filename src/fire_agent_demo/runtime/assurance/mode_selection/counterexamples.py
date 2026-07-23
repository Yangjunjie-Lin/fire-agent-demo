"""Durable replay fixtures for Prompt 7 mode-selection mismatches."""

from __future__ import annotations

import json
from pathlib import Path

from ..contracts import PlanVersion
from ..contracts.common import stable_hash
from ..graph import ACTAHGraph
from ..invalidation import InvalidationPropagationResult
from .pipeline import ModeSelectionAnalysisBundle


def persist_mode_counterexample(
    directory: str | Path,
    *,
    graph: ACTAHGraph,
    plan_version: PlanVersion,
    propagation: InvalidationPropagationResult,
    analysis: ModeSelectionAnalysisBundle,
    gold_mode: str,
    difference: dict[str, object],
    selector_version: str,
    config_hash: str,
) -> Path | None:
    if analysis.decision.selected_mode == gold_mode and not difference:
        return None
    identity = {
        "event_id": propagation.event.event_id,
        "gold_mode": gold_mode,
        "predicted_mode": analysis.decision.selected_mode,
        "selector_version": selector_version,
        "config_hash": config_hash,
    }
    counterexample_id = f"MODE_CEX_{stable_hash(identity)[:24].upper()}"
    payload = {
        "counterexample_id": counterexample_id,
        "actah_graph": graph.to_dict(),
        "plan_version": plan_version.to_dict(),
        "propagation_result": propagation.to_dict(include_graph=False),
        "cut_analysis": analysis.cut_analysis.to_dict(),
        "dominator_analysis": analysis.dominator_analysis.to_dict(),
        "local_feasibility": analysis.local_feasibility.to_dict(),
        "gold_mode": gold_mode,
        "predicted_mode": analysis.decision.selected_mode,
        "decision_trace": [item.to_dict() for item in analysis.decision.decision_trace],
        "difference": difference,
        "selector_version": selector_version,
        "config_hash": config_hash,
    }
    target_directory = Path(directory)
    target_directory.mkdir(parents=True, exist_ok=True)
    target = target_directory / f"{counterexample_id.lower()}.json"
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return target


__all__ = ["persist_mode_counterexample"]
