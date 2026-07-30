# Permanent Prompt 8 counterexamples

These replay records are append-only. A fixed counterexample remains here as a
regression input and is never deleted to improve aggregate repair metrics.

- `CEX_REPAIR_BLOCKED_LOW_COST.json`: blocked action selected by a naive cost-only method.
- `CEX_REPAIR_LLM_CATALOG_BYPASS.json`: model proposal invents an action ID.
- `CEX_REPAIR_FINAL_GATE_OVERRIDE.json`: candidate attempts to treat a deny as release.
