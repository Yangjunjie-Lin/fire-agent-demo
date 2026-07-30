# Shadow Mode

`build_pcf_shadow_snapshot` reads current plan, ACTAH graph, certificates and runtime context and builds a full-history diagnostic. It compiles a PCF only with an explicit frontier selection; otherwise its status is `PCF_NOT_COMPILED`.

Shadow mode is a separate return object and does not alter the frozen `AChamTransitionResult`. It never invokes an LLM, invalidation, mode selection, MARP, selective reverification, Safety, HITL or Final Gate. Both `real_world_execution_allowed` and `allow_persist` are fixed false. It performs no database write.

Tests compare the full business-result projection before and after a shadow call, including selected mode, release eligibility, Safety, HITL, Final Gate, plan version, certificate disposition and LLM call count. Shadow diagnostics are not theorem evidence.
