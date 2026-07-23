# Baseline Registry v1

The registry contains exactly the frozen 11 methods: Prompt-only LLM, Full LLM Replanning, Full Pipeline Re-run, Threshold Router, Classical Plan Repair, Generic ATMS/TMS, PRIAR-style, Policy Trajectory Guard, Verification-Aware Planner, Dynamic Assurance Case, and A-CHAM.

Each entry records source/reference, implemented capability, omitted capability, adapter, config, fairness, tests/contract status, and known limitation. Offline deterministic adapters are explicitly marked approximation where a published external implementation is unavailable; no baseline receives A-CHAM cut, MARP, or selective-cache logic. Every method uses the same public input projection, event/state/action catalog, verifier, HITL/final gate policy, resource versions, time limit, and output schema.

Model-labelled baselines use an offline stub path only. No paid provider is called and no formal result is presented as a real model result.
