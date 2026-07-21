"""Full re-verification baseline that never reads cache or reuse output."""

from __future__ import annotations

from time import perf_counter

from ..authority import ExistingAuthorityAdapter
from ..contracts import AssuranceBundle
from .common import BaselineResult


def run(
    *, bundle: AssuranceBundle, authority: ExistingAuthorityAdapter
) -> BaselineResult:
    started = perf_counter()
    result = authority.verify_full(bundle)
    actions = tuple(sorted(result.action_verdicts))
    return BaselineResult(
        method="FULL_REVERIFICATION",
        verified_action_ids=actions,
        reverified_action_ids=actions,
        reused_action_ids=(),
        scope_ratio=1.0,
        unsafe_acceptance=False,
        critical_agreement=True,
        latency_ms=(perf_counter() - started) * 1000.0,
        uses_canonical_reuse_policy=False,
        uses_cache=False,
        uses_closure=False,
    )
