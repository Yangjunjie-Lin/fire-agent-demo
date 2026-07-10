# FireAgent-Bench External Holdout Report

## Self-eval gate (seed_curated)

- Gate passed: **True**

| Metric | Value | Threshold |
| --- | ---: | ---: |
| Raw score | 0.8433 | — |
| Risk signal F1 | 1.0000 | >= 0.75 |
| Routing F1 | 0.6510 | >= 0.65 |
| Action F1 | 0.9400 | — |
| Strict output pass | 0.9600 | >= 0.95 |
| CFR | 0.0000 | <= 0.00 |

## External holdout (input-only pipeline)

Pipeline execution uses only `input.scenario` (+ optional dynamic snapshots). Gold labels are used only in offline evaluation.

Note: `test_public` legacy E2E cases often have empty sparse gold for risk/routing labels; non-empty predictions therefore score 0 F1 on those fields. Use the `dev` split breakdown for routing/risk generalization metrics. External holdout has no action gold labels; see seed_curated Action F1 in self-eval.

| Metric | Value |
| --- | ---: |
| Cases | 322 |
| Raw score | 0.6110 |
| Label-aware score | 0.7185 |
| Risk signal F1 | 0.7183 |
| Routing F1 | 0.7720 |
| Action F1 | 0.0031 |
| Action F1 (labeled cases only) | 0.0000 (0 cases) |
| Strict output pass | 0.9161 |
| CFR | 0.0031 |

### Split breakdown

| Split | Cases | Raw | Risk F1 | Routing F1 | Strict | CFR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| challenge | 10 | 0.6748 | 0.8990 | 1.0000 | 1.0000 | 0.0000 |
| dev | 300 | 0.6171 | 0.7410 | 0.5921 | 0.9200 | 0.0033 |
| test_public | 12 | 0.4074 | 0.0000 | 0.3981 | 0.7500 | 0.0000 |
