# System Architecture

The canonical path is deterministic input canonicalization → deterministic SAFE-Router → selected 4A/4B/4C execution → deterministic risk/confidence → constrained Agent Brain → deterministic Safety Checker → deterministic HITL → deterministic Composer → fail-closed Final Gate.

The LLM Agent Brain performs constrained action selection, prioritization and evidence binding within a deterministic action and safety envelope. It cannot create unauthorized actions, remove mandatory blocks, bypass HITL, modify risk thresholds or control final release.

`llm_mock` and `llm_api` use the same strict JSON Schema, semantic validator, and deterministic merger. Any invalid JSON, unknown ID, authority field, missing mandatory action, weakened confirmation, or safety invariant violation causes a complete deterministic fallback.

The external `PipelineSupervisor` validates request/config/resources, supplies cooperative cancellation and stage reporting, enforces timeouts and the single-LLM boundary, validates every canonical stage and cross-stage invariant, and emits audit/evaluation records. Python worker threads are not described as forcibly terminated.

When the Final Gate blocks release, the complete briefing is audit-only under `internal_briefing`; the user-visible response contains no assistive actions or action titles.

Only Agent Brain may call a model. `real_world_execution_allowed=false` and `allow_persist=false` are invariant.
