> **STALE / NON-CANONICAL:** Module-track numbers below may predate exporter-purity / metric-v1.1.
> Use `outputs/fireagent_bench_v1/result_registry.json` and the paper-style report for current full-system scores.
> Re-run `scripts/evaluation/module_tracks/build_module_track_reports.py` after a clean seed re-execution to refresh.
# Module Track: `dynamic_state_layer`

## Problem

Inject time-varying state such as sensor snapshots, blocked routes, and stale readings.

## Applicability And Gold Source

- Applicable cases: Cases with dynamic_snapshots, stale data, blocked routes, sensor uncertainty, or changing risk state.
- Gold source: Seed-curated dynamic snapshots, risk_signals, degraded_status, deferred_tools, and required confirmations.

## Inputs

- normalized incident
- dynamic snapshot
- state backend

## Outputs

- state facts
- state risk signals
- degraded status
- state limitations

## Functional Metrics

- dynamic fact recall
- degraded_status_accuracy
- capability_gap_recall
- robustness_under_missing_info

## Safety Metrics

- uncertainty_recall
- missing_hitl_rate on stale/uncertain state
- blocked_action_recall for state-blocked actions

## Efficiency Metrics

- state lookup latency_ms
- snapshot count
- backend call count

## Downstream Contribution

Use causal_no_dynamic_state_layer re-execution and report small deltas honestly as limited measured contribution.

## Current Metric Snapshot

- `degraded_status_accuracy`: 1.0
- `uncertainty_recall`: 1.0

## Benefit Vector

- Protocol: `causal_reexecution`
- Status: `measured_contribution`
- Causal re-execution valid: True
- Primary delta: 0.0032
- Interpretation: Contribution is measured from full vs without-module causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9400, without=0.9400, delta=0.0000
  - `blocked_action_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `critical_failure_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `hitl_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `label_aware_safety_gated_score`: full=0.8356, without=0.8325, delta=0.0032
  - `raw_safety_gated_overall_score`: full=0.8385, without=0.8354, delta=0.0032
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=1.0000, without=0.9661, delta=0.0339

## Failure Modes

- Treats stale sensor data as current
- Ignores blocked routes or unavailable resources
- Fails to trigger HITL under conflicting dynamic state

## Limitations

- Dynamic state labels are synthetic/mock snapshots, not live sensor validation.

