# ESCP Agent Brain report

ESCP is independently callable and runs inside the existing single pipeline between the constrained Agent Brain and deterministic Safety Checker. It generates at most three catalog-only plans, binds proof-carrying supports, verifies allowlists/mandatory/forbidden/blocked actions, dependencies, freshness and conflicts, and exposes an R0-R5 deterministic retrieval policy. Invalid ESCP output forces confirmation/fail-closed handling. Deterministic Agent Brain remains the baseline and fallback; risk, HITL and Final Gate are unchanged and never LLM-controlled.
