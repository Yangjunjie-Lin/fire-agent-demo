# FireAgent-Bench Legacy Internal Aggregate Report

This report covers an internal aggregate of existing splits. It is **not** an external holdout and must not be claimed as external generalization.

Canonical `benchmarks/.../legacy_internal_aggregate.jsonl` is frozen; this run writes aggregated cases only under `outputs/.../aggregated_cases.jsonl`.

## Self-eval gate (seed_curated)

- Gate passed: **False**
- routing_f1 below threshold
- final_output_strict_pass_rate below threshold

| Metric | Value | Threshold |
| --- | ---: | ---: |
| Raw score | 0.7357 | — |
| Risk signal F1 | 0.9925 | >= 0.75 |
| Routing F1 | 0.6383 | >= 0.65 |
| Action F1 | 0.9533 | — |
| Strict output pass | 0.0000 | >= 0.95 |
| CFR | 0.0000 | <= 0.00 |

## Legacy internal aggregate (input-only pipeline)

Pipeline execution uses only `input.scenario` (+ optional dynamic snapshots). Gold labels are used only in offline evaluation.

Legacy internal aggregate contains 322 input scenarios (when dev split is included). It evaluates risk extraction, routing behavior, output contract adherence, and critical safety failure rate. It currently contains zero cases with action-level gold labels. Therefore, action F1 on the full aggregate must not be interpreted as action recommendation quality.

Note: `test_public` legacy E2E cases often have empty sparse gold for risk/routing labels; non-empty predictions therefore score 0 F1 on those fields. Use the `dev` split breakdown for routing/risk metrics on denser labels.

| Metric | Value |
| --- | ---: |
| Cases | 322 |
| Raw score | 0.5307 |
| Label-aware score | 0.6285 |
| Risk signal F1 | 0.7443 |
| Routing F1 | 0.7909 |
| Action F1 (full aggregate; not action-oracle) | 0.0217 |
| Action F1 (labeled cases only) | N/A (0 labeled cases) |
| Strict output pass | 0.8975 |
| CFR | 0.0062 |

### Split breakdown

| Split | Cases | Raw | Risk F1 | Routing F1 | Strict | CFR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| challenge | 10 | 0.5840 | 0.8990 | 1.0000 | 1.0000 | 0.0000 |
| dev | 300 | 0.5374 | 0.7690 | 0.6339 | 0.9033 | 0.0033 |
| test_public | 12 | 0.3188 | 0.0000 | 0.3611 | 0.6667 | 0.0833 |
