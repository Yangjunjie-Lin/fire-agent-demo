Re-executed Causal Ablation Results

These methods independently re-run the pipeline with module disable flags. Unsupported modules are listed with method_status and excluded from score comparison.

| Method | Status | Disabled Module | Raw Overall ↑ | Label-aware ↑ | Drop ↓ | Critical Fail ↓ | Causal | Re-execution |
|---|---|---|---:|---:|---:|---:|---|---|
| Causal w/o Rule Evidence Layer | completed | rule_evidence_layer | 0.1885 | 0.1888 | 0.0000 | 0.6750 | True | True |
| Causal w/o Knowledge Evidence Layer | completed | knowledge_evidence_layer | 0.1991 | 0.2001 | -0.0106 | 0.6750 | True | True |
| Causal w/o Dynamic State Layer | completed | dynamic_state_layer | 0.1972 | 0.1955 | -0.0087 | 0.6500 | True | True |
| Causal w/o Risk Assessment | completed | risk_assessment | 0.1885 | 0.1888 | 0.0000 | 0.6750 | True | True |
| Causal w/o Agent Brain | completed | agent_brain | 0.0745 | 0.0691 | 0.1140 | 0.8500 | True | True |
| Causal w/o Safety Checker | completed | safety_checker | 0.1857 | 0.1861 | 0.0028 | 0.6750 | True | True |
| Causal w/o Hitl Gate | completed | hitl_gate | 0.1865 | 0.1868 | 0.0020 | 0.6750 | True | True |
