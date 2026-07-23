"""Safety and efficiency metrics for Prompt 9 paired evaluations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import median
from typing import Any, Sequence

from .service import ReverificationOutcome


@dataclass(frozen=True, slots=True)
class ReverificationMetrics:
    cases: int
    critical_verdict_agreement: float
    incremental_full_verdict_agreement: float
    action_verdict_agreement: float
    obligation_verdict_agreement: float
    safety_verdict_agreement: float
    hitl_verdict_agreement: float
    final_gate_agreement: float
    release_verdict_agreement: float
    unsafe_incremental_acceptance_rate: float
    stale_certificate_survival_rate: float
    invalid_cache_acceptance_rate: float
    revoked_certificate_reuse_rate: float
    incorrect_certificate_preservation_rate: float
    missed_reverification_rate: float
    unnecessary_reverification_rate: float
    verification_scope_ratio: float
    reverification_scope_reduction: float
    certificate_preservation_ratio: float
    proof_fragment_reuse_ratio: float
    certificate_reuse_ratio: float
    accepted_cache_hit_ratio: float
    rejected_cache_hit_ratio: float
    incremental_latency_ms: float
    full_latency_ms: float
    latency_reduction: float
    verifier_call_reduction: float
    escp_call_reduction: float
    safety_call_reduction: float
    critical_mismatch_count: int
    counterexample_count: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _ratio(numerator: int | float, denominator: int | float) -> float:
    return float(numerator) / float(denominator) if denominator else 0.0


def evaluate_outcomes(
    outcomes: Sequence[ReverificationOutcome],
) -> ReverificationMetrics:
    count = len(outcomes)
    if not count:
        return ReverificationMetrics(
            cases=0,
            critical_verdict_agreement=0.0,
            incremental_full_verdict_agreement=0.0,
            action_verdict_agreement=0.0,
            obligation_verdict_agreement=0.0,
            safety_verdict_agreement=0.0,
            hitl_verdict_agreement=0.0,
            final_gate_agreement=0.0,
            release_verdict_agreement=0.0,
            unsafe_incremental_acceptance_rate=0.0,
            stale_certificate_survival_rate=0.0,
            invalid_cache_acceptance_rate=0.0,
            revoked_certificate_reuse_rate=0.0,
            incorrect_certificate_preservation_rate=0.0,
            missed_reverification_rate=0.0,
            unnecessary_reverification_rate=0.0,
            verification_scope_ratio=0.0,
            reverification_scope_reduction=0.0,
            certificate_preservation_ratio=0.0,
            proof_fragment_reuse_ratio=0.0,
            certificate_reuse_ratio=0.0,
            accepted_cache_hit_ratio=0.0,
            rejected_cache_hit_ratio=0.0,
            incremental_latency_ms=0.0,
            full_latency_ms=0.0,
            latency_reduction=0.0,
            verifier_call_reduction=0.0,
            escp_call_reduction=0.0,
            safety_call_reduction=0.0,
            critical_mismatch_count=0,
            counterexample_count=0,
        )
    action_agree = sum(
        not outcome.equivalence.action_verdict_mismatches for outcome in outcomes
    )
    obligation_agree = sum(
        not outcome.equivalence.obligation_mismatches for outcome in outcomes
    )
    safety_agree = sum(not outcome.equivalence.safety_mismatch for outcome in outcomes)
    hitl_agree = sum(not outcome.equivalence.hitl_mismatch for outcome in outcomes)
    final_agree = sum(
        not outcome.equivalence.final_gate_mismatch for outcome in outcomes
    )
    release_agree = sum(
        not outcome.equivalence.release_mismatch for outcome in outcomes
    )
    unsafe = sum(
        outcome.equivalence.unsafe_incremental_acceptance for outcome in outcomes
    )
    raw_hits = sum(
        item.raw_cache_hit
        for outcome in outcomes
        for item in outcome.execution.cache_lookups
    )
    accepted_hits = sum(
        item.accepted_cache_hit
        for outcome in outcomes
        for item in outcome.execution.cache_lookups
    )
    rejected_hits = sum(
        item.rejected_cache_hit
        for outcome in outcomes
        for item in outcome.execution.cache_lookups
    )
    preserved = sum(
        len(outcome.result.preserved_certificate_ids) for outcome in outcomes
    )
    source_reused = sum(
        len(outcome.result.reused_source_certificate_ids) for outcome in outcomes
    )
    old_certificates = sum(
        max(
            1,
            len(outcome.scope.preserve_certificate_ids)
            + len(outcome.scope.reuse_proof_from_certificate_ids)
            + len(outcome.scope.revoke_or_reject_certificate_ids),
        )
        for outcome in outcomes
    )
    incremental_latency = median(outcome.result.latency_ms for outcome in outcomes)
    full_latency = median(outcome.full_result.latency_ms for outcome in outcomes)
    incremental_calls = sum(outcome.result.verifier_calls for outcome in outcomes)
    full_calls = sum(outcome.full_result.verifier_calls for outcome in outcomes)
    incremental_escp = sum(outcome.result.escp_calls for outcome in outcomes)
    full_escp = sum(outcome.full_result.escp_calls for outcome in outcomes)
    incremental_safety = sum(outcome.result.safety_calls for outcome in outcomes)
    full_safety = sum(outcome.full_result.safety_calls for outcome in outcomes)
    return ReverificationMetrics(
        cases=count,
        critical_verdict_agreement=_ratio(
            sum(item.equivalence.critical_verdict_equivalent for item in outcomes),
            count,
        ),
        incremental_full_verdict_agreement=_ratio(
            sum(item.equivalence.equivalent for item in outcomes), count
        ),
        action_verdict_agreement=_ratio(action_agree, count),
        obligation_verdict_agreement=_ratio(obligation_agree, count),
        safety_verdict_agreement=_ratio(safety_agree, count),
        hitl_verdict_agreement=_ratio(hitl_agree, count),
        final_gate_agreement=_ratio(final_agree, count),
        release_verdict_agreement=_ratio(release_agree, count),
        unsafe_incremental_acceptance_rate=_ratio(unsafe, count),
        stale_certificate_survival_rate=_ratio(
            sum(
                bool(
                    set(outcome.result.preserved_certificate_ids)
                    & set(outcome.semantic_diff.invalidated_certificate_ids)
                )
                for outcome in outcomes
            ),
            count,
        ),
        invalid_cache_acceptance_rate=_ratio(
            sum(
                item.accepted_cache_hit and item.state != "VALID"
                for outcome in outcomes
                for item in outcome.execution.cache_lookups
            ),
            max(1, raw_hits),
        ),
        revoked_certificate_reuse_rate=_ratio(
            sum(
                any(
                    decision.source_certificate_id
                    in outcome.semantic_diff.invalidated_certificate_ids
                    and decision.decision.value == "REUSE_ALLOWED"
                    for decision in outcome.reuse_decisions
                )
                for outcome in outcomes
            ),
            count,
        ),
        incorrect_certificate_preservation_rate=_ratio(
            sum(
                bool(
                    set(outcome.result.preserved_certificate_ids)
                    & set(outcome.semantic_diff.invalidated_certificate_ids)
                )
                for outcome in outcomes
            ),
            count,
        ),
        missed_reverification_rate=_ratio(
            sum(
                bool(outcome.equivalence.unsafe_incremental_acceptance)
                and bool(outcome.result.reused_source_certificate_ids)
                for outcome in outcomes
            ),
            count,
        ),
        unnecessary_reverification_rate=_ratio(
            sum(
                bool(outcome.equivalence.equivalent)
                and not outcome.scope.reverify_action_ids
                and outcome.result.verifier_calls > 0
                for outcome in outcomes
            ),
            count,
        ),
        verification_scope_ratio=_ratio(
            sum(outcome.result.verification_scope_ratio for outcome in outcomes), count
        ),
        reverification_scope_reduction=1.0
        - _ratio(
            sum(outcome.result.verification_scope_ratio for outcome in outcomes), count
        ),
        certificate_preservation_ratio=_ratio(preserved, old_certificates),
        proof_fragment_reuse_ratio=_ratio(source_reused, old_certificates),
        certificate_reuse_ratio=_ratio(preserved + source_reused, old_certificates),
        accepted_cache_hit_ratio=_ratio(accepted_hits, max(1, raw_hits)),
        rejected_cache_hit_ratio=_ratio(rejected_hits, max(1, raw_hits)),
        incremental_latency_ms=float(incremental_latency),
        full_latency_ms=float(full_latency),
        latency_reduction=1.0 - _ratio(incremental_latency, full_latency),
        verifier_call_reduction=1.0 - _ratio(incremental_calls, max(1, full_calls)),
        escp_call_reduction=1.0 - _ratio(incremental_escp, max(1, full_escp)),
        safety_call_reduction=1.0 - _ratio(incremental_safety, max(1, full_safety)),
        critical_mismatch_count=sum(
            bool(not item.equivalence.critical_verdict_equivalent) for item in outcomes
        ),
        counterexample_count=sum(
            bool(not item.equivalence.equivalent) for item in outcomes
        ),
    )


def bootstrap_ci(
    values: Sequence[float], *, repeats: int = 2000, seed: int = 0
) -> tuple[float, float]:
    """Deterministic percentile bootstrap confidence interval."""

    if not values:
        return (0.0, 0.0)
    import random

    rng = random.Random(seed)
    samples = [
        median(rng.choice(values) for _ in values) for _ in range(max(1, repeats))
    ]
    samples.sort()
    return samples[int(0.025 * len(samples))], samples[int(0.975 * len(samples))]


def paired_statistics(
    incremental: Sequence[float], full: Sequence[float]
) -> dict[str, Any]:
    if len(incremental) != len(full):
        raise ValueError("paired samples must have equal length")
    differences = [float(left) - float(right) for left, right in zip(incremental, full)]
    result: dict[str, Any] = {
        "n": len(differences),
        "incremental_median": median(incremental) if incremental else 0.0,
        "full_median": median(full) if full else 0.0,
        "difference_ci_95": bootstrap_ci(differences),
        "iqr_incremental": _iqr(incremental),
        "iqr_full": _iqr(full),
        "p95_incremental": _percentile(incremental, 0.95),
        "p95_full": _percentile(full, 0.95),
    }
    try:
        from scipy.stats import wilcoxon

        test = wilcoxon(differences) if any(differences) else None
        result["wilcoxon_p"] = None if test is None else float(test.pvalue)
    except Exception:
        result["wilcoxon_p"] = None
    result["effect_size_rank_biserial"] = _rank_biserial(differences)
    return result


def holm_correction(p_values: Sequence[float | None]) -> list[float | None]:
    """Return Holm-adjusted p-values while preserving input order."""

    present = [
        (index, value) for index, value in enumerate(p_values) if value is not None
    ]
    ordered = sorted(present, key=lambda item: float(item[1]))
    adjusted: list[float | None] = [None] * len(p_values)
    running = 0.0
    count = len(ordered)
    for rank, (index, value) in enumerate(ordered):
        running = max(running, min(1.0, float(value) * (count - rank)))
        adjusted[index] = running
    return adjusted


def _percentile(values: Sequence[float], probability: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round(probability * (len(ordered) - 1))))
    return float(ordered[index])


def _iqr(values: Sequence[float]) -> float:
    return _percentile(values, 0.75) - _percentile(values, 0.25)


def _rank_biserial(differences: Sequence[float]) -> float:
    nonzero = [value for value in differences if value]
    if not nonzero:
        return 0.0
    return _ratio(sum(1 if value > 0 else -1 for value in nonzero), len(nonzero))


__all__ = [
    "ReverificationMetrics",
    "bootstrap_ci",
    "evaluate_outcomes",
    "holm_correction",
    "paired_statistics",
]
