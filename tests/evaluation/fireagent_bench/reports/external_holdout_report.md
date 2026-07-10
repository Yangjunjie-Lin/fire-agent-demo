# FireAgent-Bench External Holdout Report

## Self-eval gate (seed_curated)

- Gate passed: **False**
- risk_signal_f1 below threshold
- routing_f1 below threshold
- final_output_strict_pass_rate below threshold

| Metric | Value | Threshold |
| --- | ---: | ---: |
| Raw score | 0.7229 | — |
| Risk signal F1 | 0.6307 | >= 0.75 |
| Routing F1 | 0.4636 | >= 0.65 |
| Action F1 | 0.8800 | — |
| Strict output pass | 0.7000 | >= 0.95 |
| CFR | 0.0000 | <= 0.00 |

## External holdout (input-only pipeline)

Pipeline execution uses only `input.scenario` (+ optional dynamic snapshots). Gold labels are used only in offline evaluation.

Note: `test_public` legacy E2E cases often have empty sparse gold for risk/routing labels; non-empty predictions therefore score 0 F1 on those fields. Use the `dev` split breakdown for routing/risk generalization metrics.

| Metric | Value |
| --- | ---: |
| Cases | 322 |
| Raw score | 0.6194 |
| Label-aware score | 0.6915 |
| Risk signal F1 | 0.6713 |
| Routing F1 | 0.7742 |
| Action F1 | 0.0031 |
| Strict output pass | 0.8758 |
| CFR | 0.0155 |

### Split breakdown

| Split | Cases | Raw | Risk F1 | Routing F1 | Strict | CFR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| challenge | 10 | 0.2730 | 0.4655 | 0.4786 | 0.0000 | 0.4000 |
| dev | 300 | 0.6385 | 0.7050 | 0.6139 | 0.9200 | 0.0033 |
| test_public | 12 | 0.4319 | 0.0000 | 0.4037 | 0.5000 | 0.0000 |
