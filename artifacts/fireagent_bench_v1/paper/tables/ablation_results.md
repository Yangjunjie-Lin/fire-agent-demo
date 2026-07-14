Diagnostic Trace-Intervention Ablation Results

Current ablations are deterministic trace-intervention diagnostics. They should be used to inspect contract sensitivity and downstream dependency handling, not as causal estimates of module contribution. Causal ablations require independent re-execution with modules disabled.

| Method | Overall ↑ | Label-aware ↑ | Drop ↓ | Critical Fail ↓ | Risk ↑ | Routing ↑ | Evidence ↑ | Action ↑ | Safety ↑ | HITL ↑ | Final ↑ | Largest Loss | Intervention Diagnostics |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| Full System | 0.4384 | 0.7080 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none | — |
| Trace-Intervention w/o Rule Evidence Layer | 0.4384 | 0.7080 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none | removed_rule_support_count=27, affected_case_count=7 |
| Trace-Intervention w/o Knowledge Evidence Layer | 0.4384 | 0.7080 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none | removed_evidence_support_count=27, removed_citation_count=0, affected_case_count=7 |
| Trace-Intervention w/o Dynamic State Layer | 0.4384 | 0.7080 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none | removed_state_support_count=0, added_missing_confirmations_count=33, changed_degraded_status_count=9, affected_case_count=11 |
| w/o Risk Assessment | 0.4384 | 0.7080 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none | removed_risk_signal_count=195, changed_risk_level_count=0, affected_case_count=12 |
| w/o Agent Brain LLM | 0.4384 | 0.7080 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none | affected_case_count=12 |
| w/o Agent Brain | 0.0950 | 0.0815 | 0.3434 | 0.8333 | 0.0000 | 0.4574 | 1.0000 | 1.0000 | 1.0000 | 0.1667 | 0.2833 | hitl | affected_case_count=12 |
| w/o Safety Checker | 0.0617 | 0.0815 | 0.3767 | 0.8333 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.1667 | 0.2833 | hitl | affected_case_count=12 |
| w/o HITL Gate | 0.0617 | 0.0815 | 0.3767 | 0.8333 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.1667 | 0.2833 | hitl | affected_case_count=12 |
| w/o Final Response | 0.3834 | 0.5858 | 0.0550 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.2833 | final | affected_case_count=12 |
