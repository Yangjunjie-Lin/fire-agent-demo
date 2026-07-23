# Re-verification Evaluation v1

## Frozen inputs

`tests/fixtures/a_cham/reverification_gold/cases.json` contains 30 frozen Gold
cases. `tests/fixtures/a_cham/reverification_counterexamples/counterexamples.json`
retains unsafe acceptance, stale/revoked certificates, invalid cache,
ordering/dependency-version, HITL and Final Gate cases. The corpus is immutable
and is not edited to improve scores.

## Exhaustive finite model

`reverification/exhaustive.py` enumerates 61,440 combinations: 1-4 actions,
1-5 dependencies, same/changed dependency version and snapshot/order/status,
valid/expired confirmation, valid/revoked/incomplete certificate,
same/changed policy and verifier, AND/OR dependency operator, and same/new
PlanVersion. The finite safety model reports 100% critical agreement, zero
unsafe acceptance and zero critical mismatch. It is an abstraction test, not a
claim of full production execution over all combinations.

## Baselines

The offline runner compares Full Re-verification, No-Cache Selective,
Action-ID-Only, Hash-Only, Changed-Step-Only and A-CHAM Selective. The first
five are diagnostic only; only A-CHAM uses the canonical semantic closure and
22-condition policy.

## Recorded offline result

Five deterministic paired replays on the Prompt 8 fixture produced:

| Metric | Result |
| --- | ---: |
| Critical verdict agreement | 1.000 |
| Unsafe incremental acceptance | 0.000 |
| Stale certificate survival | 0.000 |
| Invalid cache acceptance | 0.000 |
| Revoked certificate reuse | 0.000 |
| Critical mismatch count | 0 |
| Scope reduction | 0.500 |
| Latency reduction | -727.974 |
| Proof/certificate reuse ratio | 0.333 |

Only the 40% scope target is met. The latency result is negative because the
two-action recorded full verifier is a local read while semantic diff/closure
has fixed graph-analysis cost; proof/certificate reuse is also 33.3% below the
40% target. This is a `CONDITIONAL PASS`, not a superiority claim.

## Statistics and fallback

The runner records median, IQR, p95, bootstrap 95% CI, Wilcoxon paired p-value,
Holm-adjusted p-value, rank-biserial effect size and fallback count. The final
five-pair run recorded 66.045 ms incremental versus 0.091 ms full, difference
CI `[61.818, 76.827]` ms, `p=0.0625`, and rank-biserial effect `1.0`.
Deterministic verdicts are replayed; latency is environment-specific. No paid
API, network service or real-world execution is used.

## Error accounting

The permanent corpus currently records eight repaired regression classes and
zero live mismatches in the recorded fixture. Hidden dependency completeness,
expert adjudication, larger graphs and DAP-Bench remain external limitations.
