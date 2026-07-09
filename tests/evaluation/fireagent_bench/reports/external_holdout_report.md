# FireAgent-Bench External Holdout Report

## Self-eval gate (seed_curated)

- Gate passed: **True**

| Metric | Value | Threshold |
| --- | ---: | ---: |
| Raw score | 0.8720 | — |
| Risk signal F1 | 1.0000 | >= 0.75 |
| Routing F1 | 0.6650 | >= 0.65 |
| Action F1 | 1.0000 | — |
| Strict output pass | 1.0000 | >= 0.95 |
| CFR | 0.0000 | <= 0.00 |

## External holdout (input-only pipeline)

Pipeline execution uses only `input.scenario` (+ optional dynamic snapshots). Gold labels are used only in offline evaluation.

Note: `test_public` legacy E2E cases often have empty sparse gold for risk/routing labels; non-empty predictions therefore score 0 F1 on those fields.

| Metric | Value |
| --- | ---: |
| Cases | 22 |
| Raw score | 0.3535 |
| Label-aware score | 0.4491 |
| Risk signal F1 | 0.1455 |
| Routing F1 | 0.3196 |
| Action F1 | 0.0000 |
| Strict output pass | 0.3636 |
| CFR | 0.1818 |

### Split breakdown

| Split | Cases | Raw | Risk F1 | Routing F1 | Strict | CFR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| challenge | 10 | 0.2567 | 0.3200 | 0.2733 | 0.0000 | 0.0000 |
| test_public | 12 | 0.4341 | 0.0000 | 0.3772 | 0.6667 | 0.0000 |
