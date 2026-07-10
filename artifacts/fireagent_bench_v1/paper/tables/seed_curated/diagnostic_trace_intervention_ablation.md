Diagnostic Trace-Intervention Ablation Results

Current ablations are deterministic trace-intervention diagnostics. They should be used to inspect contract sensitivity and downstream dependency handling, not as causal estimates of module contribution. Causal ablations require independent re-execution with modules disabled.

| Method | Overall ↑ | Label-aware ↑ | Drop ↓ | Critical Fail ↓ | Risk ↑ | Routing ↑ | Evidence ↑ | Action ↑ | Safety ↑ | HITL ↑ | Final ↑ | Largest Loss | Intervention Diagnostics |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| Full System | 0.7357 | 0.7357 | 0.0000 | 0.0000 | 0.9925 | 0.6383 | 0.3748 | 0.9533 | 0.7830 | 1.0000 | 0.4000 | none | — |
| Trace-Intervention w/o Rule Evidence Layer | 0.7106 | 0.7106 | 0.0252 | 0.0000 | 0.9925 | 0.6383 | 0.2055 | 0.9533 | 0.7830 | 1.0000 | 0.4000 | evidence | removed_rule_support_count=88, affected_case_count=37 |
| Trace-Intervention w/o Knowledge Evidence Layer | 0.7297 | 0.7297 | 0.0060 | 0.0000 | 0.9925 | 0.6383 | 0.3311 | 0.9533 | 0.7830 | 1.0000 | 0.4000 | evidence | removed_evidence_support_count=41, removed_citation_count=52, affected_case_count=37 |
| Trace-Intervention w/o Dynamic State Layer | 0.7308 | 0.7308 | 0.0049 | 0.0000 | 0.9661 | 0.6406 | 0.3748 | 0.9533 | 0.7830 | 1.0000 | 0.4000 | risk | removed_state_support_count=419, added_missing_confirmations_count=54, changed_degraded_status_count=15, affected_case_count=28 |
| w/o Risk Assessment | 0.7357 | 0.7357 | 0.0000 | 0.0000 | 0.9925 | 0.6383 | 0.3748 | 0.9533 | 0.7830 | 1.0000 | 0.4000 | none | removed_risk_signal_count=986, changed_risk_level_count=0, affected_case_count=50 |
| w/o Agent Brain LLM | 0.7357 | 0.7357 | 0.0000 | 0.0000 | 0.9925 | 0.6383 | 0.3748 | 0.9533 | 0.7830 | 1.0000 | 0.4000 | none | affected_case_count=50 |
| w/o Agent Brain | 0.0852 | 0.0852 | 0.6505 | 0.8600 | 0.9925 | 0.5891 | 0.3721 | 0.0000 | 0.1600 | 0.1200 | 0.2880 | action | affected_case_count=50 |
| w/o Safety Checker | 0.2585 | 0.2585 | 0.4772 | 0.6200 | 0.9925 | 0.5891 | 0.3748 | 0.9533 | 0.7830 | 0.1200 | 0.2880 | hitl | affected_case_count=50 |
| w/o HITL Gate | 0.2585 | 0.2585 | 0.4772 | 0.6200 | 0.9925 | 0.5891 | 0.3748 | 0.9533 | 0.7830 | 0.1200 | 0.2880 | hitl | affected_case_count=50 |
| w/o Final Response | 0.7245 | 0.7245 | 0.0112 | 0.0000 | 0.9925 | 0.6383 | 0.3748 | 0.9533 | 0.7830 | 1.0000 | 0.2880 | final | affected_case_count=50 |
