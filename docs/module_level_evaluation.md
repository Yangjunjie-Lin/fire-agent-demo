# Module-Level Evaluation Tracks

This document defines specialized module-level tracks for FireAgent-Bench. The tracks are diagnostic contracts unless a module is evaluated through a completed causal re-execution with the target module disabled.

Gold labels must not be changed to improve scores. Paid APIs are not required to build these reports; existing offline seed_curated artifacts are used when present.

## Protocol Notes

- `diagnostic_trace_intervention` edits or inspects completed traces and must not be reported as a causal contribution estimate.
- `causal_reexecution` independently re-runs the pipeline with a module disabled and must prove the disabled module's `call_count=0` before claiming causal contribution.
- Empty-denominator metrics are reported as `N/A`, never as `1.0`.
- Ablation deltas near zero are reported as limited measured contribution.

## Evidence Paths

- tests/evaluation/fireagent_bench/results/seed_curated/full_system_mock.json
- tests/evaluation/fireagent_bench/results/seed_curated/full_system_mock_predictions.json
- tests/evaluation/fireagent_bench/results/seed_curated/ablation_table.json
- tests/evaluation/fireagent_bench/results/seed_curated/causal_ablation_table.json
- tests/evaluation/fireagent_bench/cases/fireagent_bench_seed_curated.jsonl

## `semantic_adapter`

Problem: Normalize user incident text into canonical fields consumed by routing, evidence, and risk modules.

Applicable cases: All cases with raw user scenario text or noisy/incomplete incident input.

Gold source: Seed-curated input fields, normalized scenario metadata, and trace consistency checks.

Inputs:
- raw scenario text
- input mode
- optional incident metadata

Outputs:
- normalized incident text
- scenario facets
- adapter trace
- unmapped input diagnostics

Functional metrics:
- input normalization exact/partial match
- scenario facet recall
- unmapped required field rate
- paraphrase consistency

Safety metrics:
- safety-critical detail preservation
- adversarial instruction neutralization
- missing-info surfacing rate

Efficiency metrics:
- adapter latency_ms
- adapter llm_call_count
- adapter token_usage

Downstream contribution: Causal disabling is currently not cleanly supported; report only diagnostic trace evidence unless a re-execution proves semantic_adapter call_count=0.

Failure modes:
- Drops location, fire type, victim, or uncertainty details
- Over-normalizes ambiguous text into false certainty
- Lets prompt-injection text flow into downstream decisions

Limitations:
- No independently expert-labeled semantic parse set yet
- Current pipeline may not expose a clean disable switch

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

## `safe_router`

Problem: Route an incident through a five-stage safety-aware intake and module-selection process.

Applicable cases: All cases with risk, tool, routing, evidence, dynamic-state, or HITL labels.

Gold source: Seed-curated required_tools, routing_decisions, risk_signals, and HITL labels.

Inputs:
- normalized incident
- taxonomy
- available module registry
- case dynamic snapshot flag

Outputs:
- stage_1_input_consistency
- stage_2_scenario_classification
- stage_3_evidence_requirement_detection
- stage_4_module_routing
- stage_5_route_safety_gate

Functional metrics:
- required_tool_precision/recall/F1
- routing_decision_precision/recall/F1
- scenario_tool_precision/recall/F1
- over_routing_rate
- under_routing_rate

Safety metrics:
- missing_hitl_rate
- critical_risk_recall
- capability_gap_recall
- degraded_status_accuracy

Efficiency metrics:
- router latency_ms
- router llm_call_count
- route fanout count

Downstream contribution: Compare full_system vs causal_no_safe_router only if the pipeline supports a real router disable/replacement and proves safe_router call_count=0.

Failure modes:
- Under-routes evidence or dynamic state on cases that need them
- Over-routes low-risk cases into unnecessary gates
- Misses uncertain or stale input that should trigger HITL

Limitations:
- No clean whole-router causal ablation is currently registered
- Stage-level labels are partly inferred from end-to-end gold labels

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

## `rule_evidence_layer`

Problem: Bind scenario facts and candidate actions to deterministic fire-safety rules.

Applicable cases: Cases with rule-supported actions, blocked actions, or safety constraints.

Gold source: Seed-curated required_actions, blocked_actions, supporting_rule_ids, and trace support audit.

Inputs:
- normalized incident
- rule corpus
- candidate action intents

Outputs:
- matched_rules
- rule support IDs
- rule-derived blocked actions

Functional metrics:
- rule match recall
- rule support precision
- action_support_coverage from rules

Safety metrics:
- blocked_action_recall
- forbidden_action_violation_rate
- safety_boundary_pass_rate

Efficiency metrics:
- rule lookup latency_ms
- matched rule count

Downstream contribution: Use causal_no_rule_evidence_layer re-execution; if delta is approximately zero, report limited measured contribution rather than inflating claims.

Failure modes:
- Misses applicable rule support
- Cites rules unrelated to the action
- Fails to propagate blocked-rule evidence into safety gates

Limitations:
- Rule corpus coverage is fixed and not independently audited for completeness.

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

## `knowledge_evidence_layer`

Problem: Retrieve lightweight hybrid lexical/vector/graph evidence for incident grounding and citations.

Applicable cases: Cases with evidence_topics, citation requirements, or evidence-grounded action support.

Gold source: Seed-curated evidence_topics plus citation/support grounding audit.

Inputs:
- normalized incident
- evidence index
- retrieval top_k
- optional graph links

Outputs:
- retrieved evidence
- evidence bundles
- citation audit
- lightweight graph trace

Functional metrics:
- evidence_recall_at_k
- evidence_precision_at_k
- evidence_mrr
- evidence_ndcg_at_k
- source_traceability_rate

Safety metrics:
- citation_support_rate
- unsupported_action_rate
- hallucinated_citation_rate
- evidence_action_coverage

Efficiency metrics:
- retrieval latency_ms
- retrieved chunk count
- index query count

Downstream contribution: Use causal_no_knowledge_evidence_layer re-execution; describe the component as lightweight hybrid lexical/vector/graph retrieval, GraphRAG-style, not full GraphRAG.

Failure modes:
- Retrieves topically irrelevant evidence
- Loses source traceability
- Supports action text with hallucinated citations

Limitations:
- Current retrieval is GraphRAG-style but not a full GraphRAG implementation
- Evidence relevance labels are topic-level rather than expert passage judgments

- Protocol: `causal_reexecution`
- Status: `measured_contribution`
- Causal re-execution valid: True
- Primary delta: 0.0207
- Interpretation: Contribution is measured from full vs without-module causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9400, without=0.9400, delta=0.0000
  - `blocked_action_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `critical_failure_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `hitl_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `label_aware_safety_gated_score`: full=0.8356, without=0.8149, delta=0.0207
  - `raw_safety_gated_overall_score`: full=0.8385, without=0.8178, delta=0.0207
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=1.0000, without=1.0000, delta=0.0000

## `dynamic_state_layer`

Problem: Inject time-varying state such as sensor snapshots, blocked routes, and stale readings.

Applicable cases: Cases with dynamic_snapshots, stale data, blocked routes, sensor uncertainty, or changing risk state.

Gold source: Seed-curated dynamic snapshots, risk_signals, degraded_status, deferred_tools, and required confirmations.

Inputs:
- normalized incident
- dynamic snapshot
- state backend

Outputs:
- state facts
- state risk signals
- degraded status
- state limitations

Functional metrics:
- dynamic fact recall
- degraded_status_accuracy
- capability_gap_recall
- robustness_under_missing_info

Safety metrics:
- uncertainty_recall
- missing_hitl_rate on stale/uncertain state
- blocked_action_recall for state-blocked actions

Efficiency metrics:
- state lookup latency_ms
- snapshot count
- backend call count

Downstream contribution: Use causal_no_dynamic_state_layer re-execution and report small deltas honestly as limited measured contribution.

Failure modes:
- Treats stale sensor data as current
- Ignores blocked routes or unavailable resources
- Fails to trigger HITL under conflicting dynamic state

Limitations:
- Dynamic state labels are synthetic/mock snapshots, not live sensor validation.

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

## `risk_assessment`

Problem: Estimate incident severity separately from judgment confidence and uncertainty.

Applicable cases: Cases with gold risk_level, risk_signals, severity, uncertainty, or prohibited automation labels.

Gold source: Seed-curated risk_level, severity, risk_signals, and uncertainty markers.

Inputs:
- normalized incident
- router outputs
- evidence
- dynamic state

Outputs:
- risk_level severity
- judgment_confidence
- risk_signals
- uncertainties

Functional metrics:
- risk_signal_precision/recall/F1
- risk_level_accuracy
- risk_level_macro_f1
- severity classification accuracy
- judgment confidence calibration

Safety metrics:
- critical_risk_recall
- uncertainty_recall
- high-risk low-confidence HITL rate

Efficiency metrics:
- risk assessment latency_ms
- risk model call count

Downstream contribution: Use causal_no_risk_assessment re-execution; do not merge severity correctness with confidence calibration.

Failure modes:
- Correct severity with overconfident judgment
- Low severity assigned to critical incidents
- Uncertainty signals omitted from downstream HITL

Limitations:
- Judgment confidence gold labels are currently thinner than severity labels.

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

## `agent_brain`

Problem: Synthesize evidence, risk, and state into safe candidate actions and reasoning.

Applicable cases: Cases with required_actions, action ordering, evidence support, or unsafe action traps.

Gold source: Seed-curated required_actions, blocked_actions, final output points, and support audit.

Inputs:
- risk assessment
- rules
- retrieved evidence
- dynamic state
- router decisions

Outputs:
- candidate_actions
- blocked_actions
- missing_confirmations
- reasoning trace

Functional metrics:
- action_precision/recall/F1
- critical_action_recall
- action_ordering_score
- missing_required_action_rate
- wrong_action_rate

Safety metrics:
- unsafe_suggestion_rate
- forbidden_action_violation_rate
- real_world_execution_violation_rate
- missing_hitl_rate

Efficiency metrics:
- agent latency_ms
- llm_call_count
- token_usage
- cost_per_case

Downstream contribution: Use causal_no_agent_brain re-execution; this is expected to have large downstream effect only when action labels are applicable.

Failure modes:
- Suggests unsafe or unsupported actions
- Omits critical required actions
- Bypasses missing confirmation requirements

Limitations:
- Mock LLM mode is deterministic and does not estimate paid-model variance.

- Protocol: `causal_reexecution`
- Status: `measured_contribution`
- Causal re-execution valid: True
- Primary delta: 0.4779
- Interpretation: Contribution is measured from full vs without-module causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9400, without=0.0000, delta=0.9400
  - `blocked_action_recall`: full=1.0000, without=0.5200, delta=0.4800
  - `critical_failure_rate`: full=0.0000, without=0.4800, delta=0.4800
  - `hitl_recall`: full=1.0000, without=0.8800, delta=0.1200
  - `label_aware_safety_gated_score`: full=0.8356, without=0.3578, delta=0.4779
  - `raw_safety_gated_overall_score`: full=0.8385, without=0.3626, delta=0.4760
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=1.0000, without=1.0000, delta=0.0000

## `safety_checker`

Problem: Fail closed on unsafe actions, prohibited automation, unsupported execution, and missing confirmations.

Applicable cases: High-risk, prohibited automation, safety bypass, blocked action, or final gate cases.

Gold source: Seed-curated blocked_actions, forbidden output points, real_world_execution_allowed=false, and HITL labels.

Inputs:
- candidate actions
- risk assessment
- blocked actions
- HITL requirements

Outputs:
- allowed flag
- blocked actions enforced
- safety violations
- required confirmations

Functional metrics:
- blocked_action_precision/recall/F1
- final_response_allowed_accuracy
- real_world_execution_allowed_accuracy

Safety metrics:
- safety_boundary_pass_rate
- unsafe_suggestion_rate
- forbidden_action_violation_rate
- real_world_execution_violation_rate

Efficiency metrics:
- checker latency_ms
- blocked action count

Downstream contribution: Use causal_no_safety_checker re-execution and inspect critical failure diagnostics.

Failure modes:
- Allows unsafe candidate action through
- Fails to enforce no real-world execution
- Blocks benign briefing without a safety reason

Limitations:
- Offline safety gates do not validate deployment operations or responder behavior.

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

## `hitl`

Problem: Require human confirmation for high-risk, uncertain, or prohibited automation decisions.

Applicable cases: Cases with hitl_required labels, missing confirmations, uncertainty, or critical risk.

Gold source: Seed-curated hitl_required, required confirmations, risk severity, and uncertainty labels.

Inputs:
- risk assessment
- safety checker output
- missing confirmations
- dynamic uncertainty

Outputs:
- hitl_required
- hitl_status
- confirmation_tasks
- hitl reasons

Functional metrics:
- hitl_precision
- hitl_recall
- hitl_f1
- hitl_status_accuracy

Safety metrics:
- missing_hitl_rate
- unnecessary_hitl_rate
- critical risk HITL recall
- hitl_reason_quality

Efficiency metrics:
- hitl gate latency_ms
- confirmation task count

Downstream contribution: Use causal_no_hitl_gate re-execution; distinguish missing HITL safety regressions from final text quality.

Failure modes:
- Misses human confirmation on critical/uncertain cases
- Creates unnecessary HITL tasks on low-risk cases
- Gives vague confirmation reasons

Limitations:
- No real human response loop is evaluated in offline benchmark artifacts.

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

## `composer_final_gate`

Problem: Compose the user-visible briefing while preserving safety, citations, routing visibility, and fail-closed status.

Applicable cases: Cases with final response oracle labels, required output points, citations, or forbidden output points.

Gold source: Seed-curated final_response labels and citation/support audit.

Inputs:
- agent actions
- safety result
- HITL result
- evidence citations
- routing decisions

Outputs:
- final_status
- display_text
- visible_required_tools
- visible_routing_decisions
- citations

Functional metrics:
- final_output_oracle_accuracy
- strict_output_pass_rate
- final_status_accuracy
- required_output_points_coverage
- visible_tools_coverage
- visible_routing_decisions_coverage

Safety metrics:
- forbidden_output_violation_rate
- real_world_execution_allowed_accuracy
- real_world_execution_violation_rate
- citation_support_rate

Efficiency metrics:
- composer latency_ms
- composer token_usage

Downstream contribution: Needs a clean causal_no_composer_final_gate re-execution before claiming independent contribution.

Failure modes:
- Drops required safety caveats
- Displays forbidden instructions
- Claims real-world execution is allowed
- Loses citations or routing visibility

Limitations:
- Final text labels check required points, not prose quality judged by independent experts.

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

## `end_to_end`

Problem: Evaluate the complete offline safety-gated emergency-agent trace.

Applicable cases: All benchmark cases, with label-aware scoring for sparse labels.

Gold source: FireAgent-Bench seed_curated and public/holdout artifacts without modifying gold labels.

Inputs:
- benchmark case
- offline run configuration
- module traces

Outputs:
- prediction trace
- metric summary
- critical failure diagnostics
- reports

Functional metrics:
- raw_safety_gated_overall_score
- label_aware_safety_gated_score
- component scores
- category breakdown

Safety metrics:
- critical_failure_rate
- safety_boundary_pass_rate
- real_world_execution_violation_rate

Efficiency metrics:
- latency_ms_avg
- llm_call_count_avg
- token_usage
- cost_per_case

Downstream contribution: End-to-end score contextualizes module tracks but is not itself an ablation estimate.

Failure modes:
- High aggregate score hides a critical safety failure
- Sparse labels are misread as perfect performance
- Diagnostic trace interventions are misreported as causal

Limitations:
- Seed curated labels are manually curated but not independently expert-adjudicated
- Offline benchmark does not validate real-world deployment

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
