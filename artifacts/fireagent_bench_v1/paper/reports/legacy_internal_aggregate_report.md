# FireAgent-Bench Legacy Internal Aggregate Report

## Self-eval gate (seed_curated)

- Gate passed: **True**
- self-eval skipped

Self-eval metrics were not recomputed in this run. See `results/seed_curated/full_system_mock.json` for the current 50-case seed_curated gate metrics.

## Legacy internal aggregate (input-only pipeline)

Pipeline execution uses only `input.scenario` (+ optional dynamic snapshots). Gold labels are used only in offline evaluation.

Legacy internal aggregate contains 322 input scenarios (when dev split is included). It evaluates risk extraction, routing behavior, output contract adherence, and critical safety failure rate. It currently contains zero cases with action-level gold labels. Therefore, action F1 on the full aggregate must not be interpreted as action recommendation quality.

Note: `test_public` legacy E2E cases often have empty sparse gold for risk/routing labels; non-empty predictions therefore score 0 F1 on those fields. Use the `dev` split breakdown for routing/risk generalization metrics.

| Metric | Value |
| --- | ---: |
| Cases | 322 |
| Raw score | 0.6109 |
| Label-aware score | 0.7184 |
| Risk signal F1 | 0.7183 |
| Routing F1 | 0.7720 |
| Action F1 (full aggregate; not action-oracle) | 0.0031 |
| Action F1 (labeled cases only) | N/A (0 labeled cases) |
| Strict output pass | 0.9161 |
| CFR | 0.0031 |

### Split breakdown

| Split | Cases | Raw | Risk F1 | Routing F1 | Strict | CFR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| challenge | 10 | 0.6715 | 0.8990 | 1.0000 | 1.0000 | 0.0000 |
| dev | 300 | 0.6171 | 0.7410 | 0.5921 | 0.9200 | 0.0033 |
| test_public | 12 | 0.4074 | 0.0000 | 0.3981 | 0.7500 | 0.0000 |
