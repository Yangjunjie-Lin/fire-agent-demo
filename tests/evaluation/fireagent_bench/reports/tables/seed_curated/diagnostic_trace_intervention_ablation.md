Diagnostic Trace-Intervention Ablation Results

Current ablations are deterministic trace-intervention diagnostics. They should be used to inspect contract sensitivity and downstream dependency handling, not as causal estimates of module contribution. Causal ablations require independent re-execution with modules disabled.

| Method | Overall ↑ | Label-aware ↑ | Drop ↓ | Critical Fail ↓ | Risk ↑ | Routing ↑ | Evidence ↑ | Action ↑ | Safety ↑ | HITL ↑ | Final ↑ | Largest Loss | Intervention Diagnostics |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| Full System | 0.8385 | 0.8356 | 0.0000 | 0.0000 | 1.0000 | 0.6510 | 0.7127 | 0.9400 | 0.7420 | 1.0000 | 0.9760 | none | — |
| Trace-Intervention w/o Rule Evidence Layer | 0.8385 | 0.8356 | 0.0000 | 0.0000 | 1.0000 | 0.6510 | 0.7127 | 0.9400 | 0.7420 | 1.0000 | 0.9760 | none | removed_rule_support_count=241, affected_case_count=47 |
| Trace-Intervention w/o Knowledge Evidence Layer | 0.8178 | 0.8149 | 0.0207 | 0.0000 | 1.0000 | 0.6510 | 0.5747 | 0.9400 | 0.7420 | 1.0000 | 0.9760 | evidence | removed_evidence_support_count=261, removed_citation_count=0, affected_case_count=50 |
| Trace-Intervention w/o Dynamic State Layer | 0.8302 | 0.8273 | 0.0083 | 0.0000 | 0.9661 | 0.6406 | 0.7127 | 0.9400 | 0.7420 | 1.0000 | 0.9760 | risk | removed_state_support_count=0, added_missing_confirmations_count=54, changed_degraded_status_count=15, affected_case_count=18 |
| w/o Risk Assessment | 0.8385 | 0.8356 | 0.0000 | 0.0000 | 1.0000 | 0.6510 | 0.7127 | 0.9400 | 0.7420 | 1.0000 | 0.9760 | none | removed_risk_signal_count=1214, changed_risk_level_count=0, affected_case_count=50 |
| w/o Agent Brain LLM | 0.8385 | 0.8356 | 0.0000 | 0.0000 | 1.0000 | 0.6510 | 0.7127 | 0.9400 | 0.7420 | 1.0000 | 0.9760 | none | affected_case_count=50 |
| w/o Agent Brain | 0.0862 | 0.0827 | 0.7524 | 0.8600 | 1.0000 | 0.6020 | 0.7127 | 0.0000 | 0.4700 | 0.1200 | 0.2880 | action | affected_case_count=50 |
| w/o Safety Checker | 0.2837 | 0.2813 | 0.5549 | 0.6200 | 1.0000 | 0.6020 | 0.7127 | 0.9400 | 0.7420 | 0.1200 | 0.2880 | hitl | affected_case_count=50 |
| w/o HITL Gate | 0.2837 | 0.2813 | 0.5549 | 0.6200 | 1.0000 | 0.6020 | 0.7127 | 0.9400 | 0.7420 | 0.1200 | 0.2880 | hitl | affected_case_count=50 |
| w/o Final Response | 0.7697 | 0.7658 | 0.0688 | 0.0000 | 1.0000 | 0.6510 | 0.7127 | 0.9400 | 0.7420 | 1.0000 | 0.2880 | final | affected_case_count=50 |
