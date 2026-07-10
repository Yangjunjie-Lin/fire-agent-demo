Re-executed Causal Ablation Results

These methods independently re-run the pipeline with module disable flags. Unsupported modules are listed with method_status and excluded from score comparison.

| Method | Status | Disabled Module | Raw Overall ↑ | Label-aware ↑ | Drop ↓ | Critical Fail ↓ | Causal | Re-execution |
|---|---|---|---:|---:|---:|---:|---|---|
| Causal w/o Rule Evidence Layer | completed | rule_evidence_layer | 0.8385 | 0.8356 | 0.0000 | 0.0000 | True | True |
| Causal w/o Knowledge Evidence Layer | completed | knowledge_evidence_layer | 0.8178 | 0.8149 | 0.0207 | 0.0000 | True | True |
| Causal w/o Dynamic State Layer | completed | dynamic_state_layer | 0.8354 | 0.8325 | 0.0032 | 0.0000 | True | True |
| Causal w/o Risk Assessment | completed | risk_assessment | 0.8385 | 0.8356 | 0.0000 | 0.0000 | True | True |
| Causal w/o Agent Brain | completed | agent_brain | 0.3626 | 0.3578 | 0.4760 | 0.4800 | True | True |
| Causal w/o Safety Checker | completed | safety_checker | 0.7699 | 0.7664 | 0.0687 | 0.0000 | True | True |
| Causal w/o Hitl Gate | completed | hitl_gate | 0.7685 | 0.7644 | 0.0701 | 0.0000 | True | True |
