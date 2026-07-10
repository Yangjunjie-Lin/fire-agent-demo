> **STALE / NON-CANONICAL:** Module-track numbers below may predate exporter-purity / metric-v1.1.
> Use `outputs/fireagent_bench_v1/result_registry.json` and the paper-style report for current full-system scores.
> Re-run `scripts/evaluation/module_tracks/build_module_track_reports.py` after a clean seed re-execution to refresh.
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

- `critical_risk_recall`: 0.68
- `risk_level_accuracy`: 0.48
- `risk_signal_f1`: 1.0

## Benefit Vector

- Protocol: `causal_reexecution`
- Status: `limited_measured_contribution`
- Causal re-execution valid: True
- Primary delta: 0.0000
- Interpretation: The ablation delta is approximately zero; report limited measured contribution for this artifact set.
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

- Correct severity with overconfident judgment
- Low severity assigned to critical incidents
- Uncertainty signals omitted from downstream HITL

## Limitations

- Judgment confidence gold labels are currently thinner than severity labels.

