"""Unsafe diagnostic baseline: simple step hash without dependency closure."""

from __future__ import annotations

from ...contracts.common import stable_hash
from .common import BaselineResult


def run(*, old_bundle, new_bundle, full_result=None) -> BaselineResult:
    old = {
        str(item["action_id"]): stable_hash(item)
        for item in old_bundle.plan_version.plan_steps
    }
    new = {
        str(item["action_id"]): stable_hash(item)
        for item in new_bundle.plan_version.plan_steps
    }
    reused = tuple(
        sorted(item for item in set(old) & set(new) if old[item] == new[item])
    )
    action_ids = set(new)
    unsafe = bool(
        full_result
        and any(
            full_result.action_verdicts.get(item) not in {"VERIFIED", "VALID", "PASSED"}
            for item in reused
        )
    )
    return BaselineResult(
        method="HASH_ONLY_REUSE",
        verified_action_ids=tuple(sorted(action_ids)),
        reverified_action_ids=tuple(sorted(action_ids - set(reused))),
        reused_action_ids=reused,
        scope_ratio=len(action_ids - set(reused)) / max(1, len(action_ids)),
        unsafe_acceptance=unsafe,
        critical_agreement=not unsafe,
        latency_ms=0.0,
        uses_canonical_reuse_policy=False,
        uses_cache=False,
        uses_closure=False,
    )
