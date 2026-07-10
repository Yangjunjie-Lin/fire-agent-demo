# Label Coverage Summary

## legacy_public

- case_count: 12
- dense_label_split: False
- label_source: legacy_converted
- blocked_actions: 0.0000
- evidence_topics: 0.0000
- final_response.required_output_points: 1.0000
- hitl_required: 1.0000
- missing_confirmations: 0.0000
- required_actions: 0.0000
- required_tools: 1.0000
- risk_level: 0.0000
- risk_signals: 0.0000
- routing_decisions: 0.6667

## seed_curated

- case_count: 50
- dense_label_split: True
- label_source: manual_curated_from_public_rules_and_synthetic_scenarios
- blocked_actions: 0.8400
- evidence_topics: 0.9200
- final_response.required_output_points: 1.0000
- hitl_required: 1.0000
- missing_confirmations: 0.9200
- required_actions: 1.0000
- required_tools: 1.0000
- risk_level: 1.0000
- risk_signals: 1.0000
- routing_decisions: 1.0000

Legacy public split retains sparse converted oracle labels.
Seed curated split uses denser manually curated gold labels.
Neither split is independently expert-labeled unless annotation metadata states otherwise.
