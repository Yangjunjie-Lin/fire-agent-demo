# FireAgent-Bench External Holdout Report

## Self-eval gate (seed_curated)

- Gate passed: **False**
- risk_signal_f1 below threshold
- routing_f1 below threshold

| Metric | Value | Threshold |
| --- | ---: | ---: |
| Raw score | 0.7533 | — |
| Risk signal F1 | 0.6307 | >= 0.75 |
| Routing F1 | 0.4460 | >= 0.65 |
| Action F1 | 0.9400 | — |
| Strict output pass | 1.0000 | >= 0.95 |
| CFR | 0.0000 | <= 0.00 |

## External holdout (input-only pipeline)

Pipeline execution uses only `input.scenario` (+ optional dynamic snapshots). Gold labels are used only in offline evaluation.

Note: `test_public` legacy E2E cases often have empty sparse gold for risk/routing labels; non-empty predictions therefore score 0 F1 on those fields. Use the `dev` split breakdown for routing/risk generalization metrics. External holdout has no action gold labels; see seed_curated Action F1 in self-eval.

| Metric | Value |
| --- | ---: |
| Cases | 322 |
| Raw score | 0.6209 |
| Label-aware score | 0.6942 |
| Risk signal F1 | 0.6713 |
| Routing F1 | 0.7818 |
| Action F1 | 0.0031 |
| Action F1 (labeled cases only) | 0.0000 (0 cases) |
| Strict output pass | 0.8913 |
| CFR | 0.0155 |

### Split breakdown

| Split | Cases | Raw | Risk F1 | Routing F1 | Strict | CFR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| challenge | 10 | 0.3066 | 0.4655 | 0.9667 | 0.3000 | 0.4000 |
| dev | 300 | 0.6385 | 0.7050 | 0.6139 | 0.9200 | 0.0033 |
| test_public | 12 | 0.4444 | 0.0000 | 0.4037 | 0.6667 | 0.0000 |
