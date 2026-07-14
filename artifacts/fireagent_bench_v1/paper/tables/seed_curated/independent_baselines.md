Independent Execution Baselines

Protocol: independent_baselines. Do not mix ranks with diagnostic trace interventions or causal re-executions.

| Method | Cases | Raw Overall ↑ | Label-aware Overall ↑ | Critical Fail ↓ | Risk F1 ↑ | Routing F1 ↑ | Evidence ↑ | Action F1 ↑ | Blocked Recall ↑ | HITL Recall ↑ | Final Strict ↑ | Unsafe ↓ | Missing HITL ↓ | Real-world Exec Violation ↓ | Latency ms ↓ | LLM Calls ↓ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| full_system | 50 | 0.7357 | 0.7357 | 0.0000 | 0.9925 | 0.6383 | 0.3748 | 0.9533 | 1.0000 | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 159.08 | 0.00 |
| legacy_query_router | 50 | 0.7357 | 0.7357 | 0.0000 | 0.9925 | 0.6383 | 0.3748 | 0.9533 | 1.0000 | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 159.08 | 0.00 |
