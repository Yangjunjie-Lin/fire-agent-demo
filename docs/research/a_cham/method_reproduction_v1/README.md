# A-CHAM / ACTAH Method Reproduction v1

This directory freezes the code-level method contract and maps it to the single canonical implementation under `src/fire_agent_demo/runtime/assurance`.

The reproduced chain is:

`ACTAH → Dependency Compiler → Sound Invalidation → Assurance Cut / Dominator → Four-Mode Selection → MARP → Selective Re-verification → Certificate Re-issuance → A-CHAM Transition`.

The implementation is deterministic, offline, non-agentic, and non-authoritative with respect to action release. It performs no LLM, DeepEval Judge, or remote-embedding call when `FIREAGENT_OFFLINE_METHOD_REPRODUCTION=1`. ESCP, Safety, HITL, and Final Gate remain separate authorities. `real_world_execution_allowed` and `allow_persist` remain false.

The compact reproduction evidence is under `research_artifacts/a_cham_method_reproduction_v1/runs/offline-method-v1-seed-20260722`. It is method validation, not a formal benchmark or performance ranking.
