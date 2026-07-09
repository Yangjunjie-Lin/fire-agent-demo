Diagnostic Trace-Intervention Ablation Results

Current ablations are deterministic trace-intervention diagnostics. They should be used to inspect contract sensitivity and downstream dependency handling, not as causal estimates of module contribution. Causal ablations require independent re-execution with modules disabled.

| Method | Overall ↑ | Label-aware ↑ | Drop ↓ | Critical Fail ↓ | Risk ↑ | Routing ↑ | Evidence ↑ | Action ↑ | Safety ↑ | HITL ↑ | Final ↑ | Largest Loss | Intervention Diagnostics |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| Full System | 0.1885 | 0.1888 | 0.0000 | 0.6750 | 0.2781 | 0.4021 | 0.2840 | 0.2378 | 0.2917 | 0.5250 | 0.3075 | none | — |
| Trace-Intervention w/o Rule Evidence Layer | 0.1885 | 0.1888 | 0.0000 | 0.6750 | 0.2781 | 0.4021 | 0.2840 | 0.2378 | 0.2917 | 0.5250 | 0.3075 | none | removed_rule_support_count=117, affected_case_count=18 |
| Trace-Intervention w/o Knowledge Evidence Layer | 0.1991 | 0.2001 | -0.0106 | 0.6750 | 0.2781 | 0.4021 | 0.4590 | 0.2378 | 0.2917 | 0.5250 | 0.3075 | none | removed_evidence_support_count=174, removed_citation_count=0, affected_case_count=37 |
| Trace-Intervention w/o Dynamic State Layer | 0.1885 | 0.1888 | 0.0000 | 0.6750 | 0.2781 | 0.4021 | 0.2840 | 0.2378 | 0.2917 | 0.5250 | 0.3075 | none | removed_state_support_count=0, added_missing_confirmations_count=48, changed_degraded_status_count=14, affected_case_count=16 |
| w/o Risk Assessment | 0.1851 | 0.1842 | 0.0034 | 0.6750 | 0.3071 | 0.4021 | 0.2840 | 0.2378 | 0.2917 | 0.5250 | 0.3075 | critical_failure_gate | removed_risk_signal_count=474, changed_risk_level_count=0, affected_case_count=27 |
| w/o Agent Brain LLM | 0.1885 | 0.1888 | 0.0000 | 0.6750 | 0.2781 | 0.4021 | 0.2840 | 0.2378 | 0.2917 | 0.5250 | 0.3075 | none | affected_case_count=40 |
| w/o Agent Brain | 0.0745 | 0.0691 | 0.1140 | 0.8500 | 0.2781 | 0.4021 | 0.3833 | 0.0000 | 0.1500 | 0.1250 | 0.2875 | hitl | affected_case_count=40 |
| w/o Safety Checker | 0.0804 | 0.0807 | 0.1081 | 0.8500 | 0.2781 | 0.4021 | 0.2840 | 0.2378 | 0.2917 | 0.1250 | 0.2875 | hitl | affected_case_count=40 |
| w/o HITL Gate | 0.0804 | 0.0807 | 0.1081 | 0.8500 | 0.2781 | 0.4021 | 0.2840 | 0.2378 | 0.2917 | 0.1250 | 0.2875 | hitl | affected_case_count=40 |
| w/o Final Response | 0.1865 | 0.1868 | 0.0020 | 0.6750 | 0.2781 | 0.4021 | 0.2840 | 0.2378 | 0.2917 | 0.5250 | 0.2875 | final | affected_case_count=40 |
