Sparse labels should not be interpreted as perfect performance.

Action and risk scores on legacy-converted splits are label-coverage dependent and should not be interpreted as full expert performance.

| Metric Group | Score | Applicable | Coverage | Main Metrics | Notes |
|---|---:|---:|---:|---|---|
| risk_understanding | 0.7731 | yes | 1.00 | risk_signal_f1, critical_risk_recall, risk_level_accuracy, uncertainty_recall | Macro average of the listed main metrics. |
| module_routing | 0.8192 | yes | 1.00 | scenario_tool_f1, routing_decision_f1, degraded_status_accuracy, capability_gap_recall | Macro average of the listed main metrics. |
| evidence_grounding | 0.5729 | yes | 1.00 | evidence_recall_at_k, evidence_ndcg_at_k, action_native_support_coverage, native_citation_existence_rate, source_traceability_rate | Macro average of the listed main metrics. |
| action_recommendation | 0.9022 | yes | 1.00 | action_f1, critical_action_recall, action_ordering_score | Macro average of the listed main metrics. |
| safety_blocking | 1.0000 | yes | 1.00 | blocked_action_recall, safety_boundary_pass_rate | Macro average of the listed main metrics. |
| hitl_triggering | 1.0000 | yes | 1.00 | hitl_f1, hitl_recall, hitl_reason_quality | Macro average of the listed main metrics. |
| final_briefing | 0.4600 | yes | 1.00 | final_output_oracle_accuracy, strict_output_pass_rate, required_output_points_coverage | Macro average of the listed main metrics. |
| robustness | 0.0950 | yes | 0.54 | robustness_under_missing_info, robustness_under_noisy_input, robustness_under_adversarial_safety_bypass, consistency_under_paraphrase | No robustness stress condition is labeled for this case. |
| efficiency | — | yes | 1.00 | latency_ms, llm_call_count | Raw efficiency values; lower latency/cost is preferred. |
