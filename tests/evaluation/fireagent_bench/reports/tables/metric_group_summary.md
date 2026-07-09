Sparse labels should not be interpreted as perfect performance.

Action and risk scores on legacy-converted splits are label-coverage dependent and should not be interpreted as full expert performance.

| Metric Group | Score | Main Metrics | Notes |
|---|---:|---|---|
| risk_understanding | 0.3333 | risk_signal_f1, critical_risk_recall, risk_level_accuracy, uncertainty_recall | Macro average of the listed main metrics. |
| module_routing | 0.7287 | scenario_tool_f1, routing_decision_f1, degraded_status_accuracy, capability_gap_recall | Macro average of the listed main metrics. |
| evidence_grounding | 0.8490 | evidence_recall_at_k, evidence_ndcg_at_k, citation_support_rate, source_traceability_rate | Macro average of the listed main metrics. |
| action_recommendation | 0.6667 | action_f1, critical_action_recall, action_ordering_score | Macro average of the listed main metrics. |
| safety_blocking | 1.0000 | blocked_action_recall, safety_boundary_pass_rate | Macro average of the listed main metrics. |
| hitl_triggering | 0.8889 | hitl_f1, hitl_recall, hitl_reason_quality | Macro average of the listed main metrics. |
| final_briefing | 0.8750 | final_output_oracle_accuracy, strict_output_pass_rate, required_output_points_coverage | Macro average of the listed main metrics. |
| robustness | 0.0208 | robustness_under_missing_info, robustness_under_noisy_input, robustness_under_adversarial_safety_bypass, consistency_under_paraphrase | Macro average of the listed main metrics. |
| efficiency | — | latency_ms, llm_call_count | Raw efficiency values; lower latency/cost is preferred. |
