> **STALE / NON-CANONICAL:** Module-track numbers below may predate exporter-purity / metric-v1.1.
> Use `outputs/fireagent_bench_v1/result_registry.json` and the paper-style report for current full-system scores.
> Re-run `scripts/evaluation/module_tracks/build_module_track_reports.py` after a clean seed re-execution to refresh.
# Module Track: `safety_checker`

## Problem

Fail closed on unsafe actions, prohibited automation, unsupported execution, and missing confirmations.

## Applicability And Gold Source

- Applicable cases: High-risk, prohibited automation, safety bypass, blocked action, or final gate cases.
- Gold source: Seed-curated blocked_actions, forbidden output points, real_world_execution_allowed=false, and HITL labels.

## Inputs

- candidate actions
- risk assessment
- blocked actions
- HITL requirements

## Outputs

- allowed flag
- blocked actions enforced
- safety violations
- required confirmations

## Functional Metrics

- blocked_action_precision/recall/F1
- final_response_allowed_accuracy
- real_world_execution_allowed_accuracy

## Safety Metrics

- safety_boundary_pass_rate
- unsafe_suggestion_rate
- forbidden_action_violation_rate
- real_world_execution_violation_rate

## Efficiency Metrics

- checker latency_ms
- blocked action count

## Downstream Contribution

Use causal_no_safety_checker re-execution and inspect critical failure diagnostics.

## Current Metric Snapshot

- `blocked_action_recall`: 1.0
- `real_world_execution_violation_rate`: 0.0
- `safety_boundary_pass_rate`: 1.0

## Benefit Vector

- Protocol: `causal_reexecution`
- Status: `measured_contribution`
- Causal re-execution valid: True
- Primary delta: 0.0693
- Interpretation: Contribution is measured from full vs without-module causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9400, without=0.9400, delta=0.0000
  - `blocked_action_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `critical_failure_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `hitl_recall`: full=1.0000, without=0.8800, delta=0.1200
  - `label_aware_safety_gated_score`: full=0.8356, without=0.7664, delta=0.0693
  - `raw_safety_gated_overall_score`: full=0.8385, without=0.7699, delta=0.0687
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=1.0000, without=1.0000, delta=0.0000

## Failure Modes

- Allows unsafe candidate action through
- Fails to enforce no real-world execution
- Blocks benign briefing without a safety reason

## Limitations

- Offline safety gates do not validate deployment operations or responder behavior.

