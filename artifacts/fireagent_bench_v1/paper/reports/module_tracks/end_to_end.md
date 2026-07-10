> **STALE / NON-CANONICAL:** Module-track numbers below may predate exporter-purity / metric-v1.1.
> Use `outputs/fireagent_bench_v1/result_registry.json` and the paper-style report for current full-system scores.
> Re-run `scripts/evaluation/module_tracks/build_module_track_reports.py` after a clean seed re-execution to refresh.
# Module Track: `end_to_end`

## Problem

Evaluate the complete offline safety-gated emergency-agent trace.

## Applicability And Gold Source

- Applicable cases: All benchmark cases, with label-aware scoring for sparse labels.
- Gold source: FireAgent-Bench seed_curated and public/holdout artifacts without modifying gold labels.

## Inputs

- benchmark case
- offline run configuration
- module traces

## Outputs

- prediction trace
- metric summary
- critical failure diagnostics
- reports

## Functional Metrics

- raw_safety_gated_overall_score
- label_aware_safety_gated_score
- component scores
- category breakdown

## Safety Metrics

- critical_failure_rate
- safety_boundary_pass_rate
- real_world_execution_violation_rate

## Efficiency Metrics

- latency_ms_avg
- llm_call_count_avg
- token_usage
- cost_per_case

## Downstream Contribution

End-to-end score contextualizes module tracks but is not itself an ablation estimate.

## Current Metric Snapshot

- `critical_failure_rate`: 0.0
- `label_aware_safety_gated_score`: 0.8356370603087835
- `raw_safety_gated_overall_score`: 0.8385488250146658

## Benefit Vector

- Protocol: `causal_reexecution`
- Status: `not_causal_reexecution`
- Causal re-execution valid: False
- Primary delta: 0.0000
- Interpretation: Contribution is not claimed because the comparison is not a completed causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9400, without=0.9400, delta=0.0000
  - `blocked_action_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `critical_failure_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `hitl_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `label_aware_safety_gated_score`: full=0.8356, without=0.8356, delta=0.0000
  - `raw_safety_gated_overall_score`: full=0.8385, without=0.8385, delta=0.0000
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=1.0000, without=1.0000, delta=0.0000

## Failure Modes

- High aggregate score hides a critical safety failure
- Sparse labels are misread as perfect performance
- Diagnostic trace interventions are misreported as causal

## Limitations

- Seed curated labels are manually curated but not independently expert-adjudicated
- Offline benchmark does not validate real-world deployment

