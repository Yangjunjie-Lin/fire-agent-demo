Diagnostic Trace-Intervention Ablation Results

Current ablations are deterministic trace-intervention diagnostics. They should be used to inspect contract sensitivity and downstream dependency handling, not as causal estimates of module contribution. Causal ablations require independent re-execution with modules disabled.

| Method | Overall ↑ | Drop ↓ | Critical Fail ↓ | Risk ↑ | Routing ↑ | Evidence ↑ | Action ↑ | Safety ↑ | HITL ↑ | Final ↑ | Largest Loss |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Full System | 0.4384 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none |
| Trace-Intervention w/o 4A Rules | 0.4384 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none |
| Trace-Intervention w/o 4B GraphRAG | 0.4384 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none |
| Trace-Intervention w/o 4C Dynamic State | 0.4384 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none |
| w/o Risk Assessment | 0.4384 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none |
| w/o Agent Brain LLM | 0.4384 | 0.0000 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.8333 | none |
| w/o Agent Brain | 0.0950 | 0.3434 | 0.8333 | 0.0000 | 0.4574 | 1.0000 | 1.0000 | 1.0000 | 0.1667 | 0.2833 | hitl |
| w/o Safety Checker | 0.0617 | 0.3767 | 0.8333 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.1667 | 0.2833 | hitl |
| w/o HITL Gate | 0.0617 | 0.3767 | 0.8333 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.1667 | 0.2833 | hitl |
| w/o Final Response | 0.3834 | 0.0550 | 0.0000 | 0.0000 | 0.4574 | 0.7986 | 0.0000 | 0.8333 | 0.8333 | 0.2833 | final |
