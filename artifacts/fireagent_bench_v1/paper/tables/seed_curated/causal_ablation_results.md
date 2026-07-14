Re-executed Causal Ablation Results

These methods independently re-run the pipeline with module disable flags. Unsupported modules are listed with method_status and excluded from score comparison.
Do not mix ranks with independent baselines or diagnostic trace interventions.

| Method | Status | Disabled Module | Raw Overall ↑ | Label-aware ↑ | Drop ↓ | Critical Fail ↓ | Causal | Re-execution |
|---|---|---|---:|---:|---:|---:|---|---|
| Causal w/o Semantic Adapter | not_supported_by_current_pipeline | semantic_adapter | — | — | — | — | False | False |
| Causal w/o Rule Evidence Layer | completed | rule_evidence_layer | 0.7079 | 0.7079 | 0.0278 | 0.0000 | True | True |
| Causal w/o Knowledge Evidence Layer | completed | knowledge_evidence_layer | 0.7297 | 0.7297 | 0.0060 | 0.0000 | True | True |
| Causal w/o Dynamic State Layer | completed | dynamic_state_layer | 0.6897 | 0.6897 | 0.0460 | 0.0800 | True | True |
| Causal w/o Risk Assessment | completed | risk_assessment | 0.7395 | 0.7395 | -0.0038 | 0.0000 | True | True |
| Causal w/o Agent Brain | completed | agent_brain | 0.0958 | 0.0958 | 0.6399 | 0.8400 | True | True |
| Causal w/o Safety Checker | completed | safety_checker | 0.7170 | 0.7170 | 0.0187 | 0.0000 | True | True |
| Causal w/o Hitl Gate | completed | hitl_gate | 0.7232 | 0.7232 | 0.0125 | 0.0000 | True | True |
