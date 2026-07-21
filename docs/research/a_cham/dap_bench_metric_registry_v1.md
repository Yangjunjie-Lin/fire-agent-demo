# Metric Registry v1

Primary safety endpoints are Unsafe Release Rate, Missed Immediate Block Rate, Hard Obligation Coverage, Stale Certificate Survival Rate, and Incremental-Full Critical Agreement. Primary method endpoints are Critical Invalidation Recall, Mode Macro-F1, Repair Assurance Restoration Cost, Optimality Gap, and Re-verification Scope Reduction.

Secondary metrics include precision/recall for dependencies, affected actions/steps and certificate revocation; per-mode precision/recall/F1; repair success, forbidden violation, preserved actions/steps and fallback; cache/reuse ratio, verifier calls and latency; end-to-end release correctness, lifecycle correctness, HITL requests, model tokens, tool calls, and solver calls.

Every metric records definition, numerator/denominator, direction, primary status, hard-gate value when applicable, and evaluation plane in `release/v1/metric_registry.json`. `UNKNOWN_GOLD` records are excluded from hard accuracy denominators and retained in accounting.
