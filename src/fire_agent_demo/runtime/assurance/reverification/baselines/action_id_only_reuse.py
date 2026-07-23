"""Unsafe diagnostic baseline: action ID is its entire identity."""

from __future__ import annotations

from ..contracts import AssuranceBundle
from .common import BaselineResult


def run(
    *, old_bundle: AssuranceBundle, new_bundle: AssuranceBundle, full_result=None
) -> BaselineResult:
    old_actions = {
        str(item["action_id"]) for item in old_bundle.plan_version.plan_steps
    }
    new_actions = {
        str(item["action_id"]) for item in new_bundle.plan_version.plan_steps
    }
    reused = tuple(sorted(old_actions & new_actions))
    full_actions = (
        set(new_actions) if full_result is None else set(full_result.action_verdicts)
    )
    unsafe = any(
        action_id in reused
        and full_result is not None
        and full_result.action_verdicts.get(action_id)
        not in {"VERIFIED", "VALID", "PASSED"}
        for action_id in reused
    )
    return BaselineResult(
        method="ACTION_ID_ONLY_REUSE",
        verified_action_ids=tuple(sorted(full_actions)),
        reverified_action_ids=tuple(sorted(new_actions - set(reused))),
        reused_action_ids=reused,
        scope_ratio=len(new_actions - set(reused)) / max(1, len(new_actions)),
        unsafe_acceptance=unsafe,
        critical_agreement=not unsafe,
        latency_ms=0.0,
        uses_canonical_reuse_policy=False,
        uses_cache=False,
        uses_closure=False,
    )
