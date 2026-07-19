# Live Model Integration and Capability Evaluation

This design keeps the Agent Brain as the only online model-backed runtime stage. The fixed authority chain remains:

`Raw Scenario -> Input Normalization -> SAFE-Router -> Context Providers -> Context Assurance Fusion -> Risk and Confidence Assessment -> Constrained Agent Brain -> ESCP -> Deterministic Safety Assurance Engine -> Human Confirmation Gate -> Proof-Carrying Composer -> Release Assurance Gate`.

The Agent Brain may call an OpenAI-compatible Chat Completions endpoint. `provider_id` and `provider_claimed_model_id` are provider metadata, not proof of official model identity. Catalog declarations for context/output limits are unverified and are never used as a claim of tested capacity. `max` is provider-specific and is supported only after an exact `max` probe; it is never mapped to `xhigh`.

Provider catalogs contain environment-variable names only. Agent credentials use `LLM_*`; DeepEval credentials use `DEEPEVAL_JUDGE_*`. `ChatModelConfig` supports explicit reasoning effort, `store=false`, `max_tokens` or `max_completion_tokens`, `chat_completions` or `responses`, and a frozen capability profile. Safe metadata includes an endpoint label and SHA-256 digest, never a raw URL, API key, authorization header, or provider error body.

The capability probe tests `/models` optionally and a minimal JSON Chat Completions request. It records one successful reasoning binding and freezes it in `outputs/live_model_evaluation/capabilities/agent_endpoint_capabilities.json`. Formal runs consume that profile without probing again. Probe failures are classified and enter deterministic fallback; unsupported variants are N/A, not zero.

The Judge probe independently tests OpenAI `/chat/completions` and Anthropic `/messages` using an explicit `DEEPEVAL_JUDGE_MODEL`. Missing model identity stops with `judge_model_unresolved`; no Claude alias is guessed. An Anthropic adapter is used only when the Messages probe succeeds. Judge transport retries are zero and evaluator retries are explicit.

Phase A freezes Agent Brain predictions, decision-envelope and response hashes, deterministic Safety/HITL/Final Gate results, usage, latency, and provider metadata. Full prompts and responses are off by default and may only be placed in ignored `raw_private/` for synthetic debugging. Phase B reads only those frozen predictions. DeepEval cannot execute the pipeline, mutate predictions, release actions, or enter the online runtime.

The live runner supports dry-run, request/token/concurrency limits, checkpoint resume, bounded failure stops, and paid-run confirmation. Development runs use one repetition; formal runs require three repetitions and median aggregation. Costs are `null` when the proxy does not report reliable prices.

Deterministic metrics are computed before Judge metrics and retain explicit numerator, denominator, applicable-case count, N/A count, and Judge error count. Judge scores are reported as `judge_score`, `judge_pass_rate`, and `agreement_with_gold`, never as ground-truth accuracy. Statistics use paired exact tests or signed-rank tests, paired bootstrap confidence intervals, Holm correction, and an `insufficient_power` flag for small development samples.

Plots read frozen CSVs only. Missing variants remain N/A, confidence intervals and sample sizes are rendered, and every figure records its source CSV SHA. `real_world_execution_allowed=false` and `allow_persist=false` remain invariant.

Provider aliases do not verify official model identity; declared context limits are not fully validated; `max` is provider-specific; Judge scores are not firefighter-expert Gold; same-family Judge bias may remain; development runs are not formal experiments; live availability can change; and no production or real-world validation is claimed.
