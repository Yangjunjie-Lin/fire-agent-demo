"""Unsafe diagnostic baseline: checks only directly changed steps."""

from __future__ import annotations

from ..semantic_diff import AssuranceSemanticDiffAnalyzer
from .common import BaselineResult


def run(*, old_bundle, new_bundle, full_result=None) -> BaselineResult:
    diff = AssuranceSemanticDiffAnalyzer().analyze(
        old_bundle=old_bundle, new_bundle=new_bundle
    )
    changed = {
        str(item["action_id"])
        for item in new_bundle.plan_version.plan_steps
        if str(item["step_id"]) in set(diff.added_step_ids)
        or any(new_id == str(item["step_id"]) for _, new_id in diff.modified_step_pairs)
        or any(
            new_id == str(item["step_id"]) for _, new_id in diff.reordered_step_pairs
        )
    }
    all_actions = {
        str(item["action_id"]) for item in new_bundle.plan_version.plan_steps
    }
    reused = all_actions - changed
    unsafe = bool(
        full_result
        and any(
            full_result.action_verdicts.get(item) not in {"VERIFIED", "VALID", "PASSED"}
            for item in reused
        )
    )
    return BaselineResult(
        method="CHANGED_STEP_ONLY",
        verified_action_ids=tuple(sorted(all_actions)),
        reverified_action_ids=tuple(sorted(changed)),
        reused_action_ids=tuple(sorted(reused)),
        scope_ratio=len(changed) / max(1, len(all_actions)),
        unsafe_acceptance=unsafe,
        critical_agreement=not unsafe,
        latency_ms=0.0,
        uses_canonical_reuse_policy=False,
        uses_cache=False,
        uses_closure=False,
    )
