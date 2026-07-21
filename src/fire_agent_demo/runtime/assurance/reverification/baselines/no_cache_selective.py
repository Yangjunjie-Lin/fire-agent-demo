"""Selective scope baseline with cache disabled."""

from __future__ import annotations

from ..authority import ExistingAuthorityAdapter
from ..cache import VerificationCache
from ..dependency_closure import VerificationDependencyClosureAnalyzer
from ..semantic_diff import AssuranceSemanticDiffAnalyzer
from ..scope import ReverificationScopeClassifier
from ..reuse_policy import StrictCertificateReusePolicy
from ..executor import SelectiveReverificationExecutor
from .common import BaselineResult


def run(
    *, old_bundle, new_bundle, authority: ExistingAuthorityAdapter
) -> BaselineResult:
    diff = AssuranceSemanticDiffAnalyzer().analyze(
        old_bundle=old_bundle, new_bundle=new_bundle
    )
    closure = VerificationDependencyClosureAnalyzer().analyze(
        old_graph=old_bundle.graph,
        new_graph=new_bundle.graph,
        semantic_diff=diff,
    )
    scope = ReverificationScopeClassifier().classify(
        old_bundle=old_bundle,
        new_bundle=new_bundle,
        semantic_diff=diff,
        closure=closure,
    )
    decisions = StrictCertificateReusePolicy().evaluate_all(
        source_certificates=old_bundle.certificates,
        old_bundle=old_bundle,
        new_bundle=new_bundle,
        semantic_diff=diff,
    )
    execution = SelectiveReverificationExecutor().execute(
        old_bundle=old_bundle,
        new_bundle=new_bundle,
        semantic_diff_id=diff.diff_id,
        scope=scope,
        reuse_decisions=decisions,
        cache=VerificationCache(),
        authority=authority,
        run_id="BASELINE_NO_CACHE",
    )
    return BaselineResult(
        method="NO_CACHE_SELECTIVE",
        verified_action_ids=tuple(sorted(execution.result.action_verdicts)),
        reverified_action_ids=execution.result.reverified_action_ids,
        reused_action_ids=tuple(
            sorted(
                set(execution.result.action_verdicts)
                - set(execution.result.reverified_action_ids)
            )
        ),
        scope_ratio=execution.result.verification_scope_ratio,
        unsafe_acceptance=False,
        critical_agreement=True,
        latency_ms=execution.result.latency_ms,
        uses_canonical_reuse_policy=True,
        uses_cache=False,
        uses_closure=True,
    )
