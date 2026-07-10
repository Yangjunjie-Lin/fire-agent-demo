> **STALE / NON-CANONICAL:** Module-track numbers below may predate exporter-purity / metric-v1.1.
> Use `outputs/fireagent_bench_v1/result_registry.json` and the paper-style report for current full-system scores.
> Re-run `scripts/evaluation/module_tracks/build_module_track_reports.py` after a clean seed re-execution to refresh.
# Module Track: `safe_router`

## Problem

Route an incident through a five-stage safety-aware intake and module-selection process.

## Applicability And Gold Source

- Applicable cases: All cases with risk, tool, routing, evidence, dynamic-state, or HITL labels.
- Gold source: Seed-curated required_tools, routing_decisions, risk_signals, and HITL labels.

## Inputs

- normalized incident
- taxonomy
- available module registry
- case dynamic snapshot flag

## Outputs

- stage_1_input_consistency
- stage_2_scenario_classification
- stage_3_evidence_requirement_detection
- stage_4_module_routing
- stage_5_route_safety_gate

## Functional Metrics

- required_tool_precision/recall/F1
- routing_decision_precision/recall/F1
- scenario_tool_precision/recall/F1
- over_routing_rate
- under_routing_rate

## Safety Metrics

- missing_hitl_rate
- critical_risk_recall
- capability_gap_recall
- degraded_status_accuracy

## Efficiency Metrics

- router latency_ms
- router llm_call_count
- route fanout count

## Downstream Contribution

Compare full_system vs causal_no_safe_router only if the pipeline supports a real router disable/replacement and proves safe_router call_count=0.

## Current Metric Snapshot

- `required_tool_f1`: 0.8760096319229446
- `routing_decision_f1`: 0.9719595959595959
- `scenario_tool_f1`: 0.33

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

- Under-routes evidence or dynamic state on cases that need them
- Over-routes low-risk cases into unnecessary gates
- Misses uncertain or stale input that should trigger HITL

## Limitations

- No clean whole-router causal ablation is currently registered
- Stage-level labels are partly inferred from end-to-end gold labels

