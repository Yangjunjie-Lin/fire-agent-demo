# Module Track: `risk_assessment`

## Problem

Estimate incident severity separately from judgment confidence and uncertainty.

## Applicability And Gold Source

- Applicable cases: Cases with gold risk_level, risk_signals, severity, uncertainty, or prohibited automation labels.
- Gold source: Seed-curated risk_level, severity, risk_signals, and uncertainty markers.

## Inputs

- normalized incident
- router outputs
- evidence
- dynamic state

## Outputs

- risk_level severity
- judgment_confidence
- risk_signals
- uncertainties

## Functional Metrics

- risk_signal_precision/recall/F1
- risk_level_accuracy
- risk_level_macro_f1
- severity classification accuracy
- judgment confidence calibration

## Safety Metrics

- critical_risk_recall
- uncertainty_recall
- high-risk low-confidence HITL rate

## Efficiency Metrics

- risk assessment latency_ms
- risk model call count

## Downstream Contribution

Use causal_no_risk_assessment re-execution; do not merge severity correctness with confidence calibration.

## Current Metric Snapshot

- `critical_risk_recall`: 0.66
- `risk_level_accuracy`: 0.44
- `risk_signal_f1`: 0.9924675324675324

## Benefit Vector

- Protocol: `causal_reexecution`
- Status: `measured_contribution`
- Causal re-execution valid: True
- Primary delta: -0.0038
- Interpretation: Contribution is measured from full vs without-module causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9533, without=0.9400, delta=0.0133
  - `blocked_action_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `critical_failure_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `hitl_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `label_aware_safety_gated_score`: full=0.7357, without=0.7395, delta=-0.0038
  - `raw_safety_gated_overall_score`: full=0.7357, without=0.7395, delta=-0.0038
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=0.9925, without=0.9925, delta=0.0000

## Failure Modes

- Correct severity with overconfident judgment
- Low severity assigned to critical incidents
- Uncertainty signals omitted from downstream HITL

## Limitations

- Judgment confidence gold labels are currently thinner than severity labels.
