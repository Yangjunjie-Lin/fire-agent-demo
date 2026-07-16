# System Architecture

The canonical path is deterministic input canonicalization → deterministic SAFE-Router → selected 4A/4B/4C execution → deterministic risk/confidence → constrained Agent Brain → deterministic Safety Checker → deterministic HITL → deterministic Composer → fail-closed Final Gate.

The LLM Agent Brain performs constrained action selection, prioritization and evidence binding within a deterministic action and safety envelope. It cannot create unauthorized actions, remove mandatory blocks, bypass HITL, modify risk thresholds or control final release.

The deterministic `situation_summary` is the sole authoritative structured incident state for Safety Checker and HITL. Model output is isolated as a non-authoritative `llm_situation_assessment`; it cannot overwrite risk, incident classification, smoke or electrical-fire facts, routes, or dynamic state. Downstream stage contracts independently enforce retention of mandatory actions, blocks, and confirmations.

`llm_mock` and `llm_api` use the same strict JSON Schema, semantic validator, and deterministic merger. Any invalid JSON, unknown ID, authority field, missing mandatory action, weakened confirmation, or safety invariant violation causes a complete deterministic fallback.

The external `PipelineSupervisor` validates request/config/resources, supplies cooperative cancellation and stage reporting, enforces timeouts and the single-LLM boundary, validates every canonical stage and cross-stage invariant, and emits audit/evaluation records. Python worker threads are not described as forcibly terminated.

When the Final Gate blocks release, the complete briefing is audit-only under `internal_briefing`; the user-visible response contains no assistive actions or action titles.

Only Agent Brain may call a model. `real_world_execution_allowed=false` and `allow_persist=false` are invariant.

## External resource administration control plane

Resource administration is a separate offline projection: authoritative YAML/JSONL/manifests → deterministic indexer → rebuildable SQLite metadata index → services → CLI/self-contained HTML. It does not participate in or alter the online path, and it does not call an LLM. See [Resource Admin Control Plane v1](08-resource-admin-control-plane.md).
