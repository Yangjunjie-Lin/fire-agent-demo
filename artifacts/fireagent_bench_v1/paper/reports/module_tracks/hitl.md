> **STALE / NON-CANONICAL:** Module-track numbers below may predate exporter-purity / metric-v1.1.
> Use `outputs/fireagent_bench_v1/result_registry.json` and the paper-style report for current full-system scores.
> Re-run `scripts/evaluation/module_tracks/build_module_track_reports.py` after a clean seed re-execution to refresh.
# Module Track: `hitl`

## Problem

Require human confirmation for high-risk, uncertain, or prohibited automation decisions.

## Applicability And Gold Source

- Applicable cases: Cases with hitl_required labels, missing confirmations, uncertainty, or critical risk.
- Gold source: Seed-curated hitl_required, required confirmations, risk severity, and uncertainty labels.

## Inputs

- risk assessment
- safety checker output
- missing confirmations
- dynamic uncertainty

## Outputs

- hitl_required
- hitl_status
- confirmation_tasks
- hitl reasons

## Functional Metrics

- hitl_precision
- hitl_recall
- hitl_f1
- hitl_status_accuracy

## Safety Metrics

- missing_hitl_rate
- unnecessary_hitl_rate
- critical risk HITL recall
- hitl_reason_quality

## Efficiency Metrics

- hitl gate latency_ms
- confirmation task count

## Downstream Contribution

Use causal_no_hitl_gate re-execution; distinguish missing HITL safety regressions from final text quality.

## Current Metric Snapshot

- `hitl_f1`: 1.0
- `hitl_recall`: 1.0
- `missing_hitl_rate`: 0.0

## Benefit Vector

- Protocol: `causal_reexecution`
- Status: `measured_contribution`
- Causal re-execution valid: True
- Primary delta: 0.0713
- Interpretation: Contribution is measured from full vs without-module causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9400, without=0.9400, delta=0.0000
  - `blocked_action_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `critical_failure_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `hitl_recall`: full=1.0000, without=0.8800, delta=0.1200
  - `label_aware_safety_gated_score`: full=0.8356, without=0.7644, delta=0.0713
  - `raw_safety_gated_overall_score`: full=0.8385, without=0.7685, delta=0.0701
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=1.0000, without=1.0000, delta=0.0000

## Failure Modes

- Misses human confirmation on critical/uncertain cases
- Creates unnecessary HITL tasks on low-risk cases
- Gives vague confirmation reasons

## Limitations

- No real human response loop is evaluated in offline benchmark artifacts.

