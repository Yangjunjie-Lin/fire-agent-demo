# Module Scripts

These scripts run core architecture modules and print structured JSON. They are run-oriented module entrypoints, not tiny unit tests.

## Numbered module entrypoints

```powershell
python scripts/modules/01_run_offline_knowledge_foundation.py
python scripts/modules/02_run_static_knowledge_refresh.py
python scripts/modules/03_run_safe_router.py
python scripts/modules/04_run_kg_graphrag_evidence.py
python scripts/modules/05_run_dynamic_state.py
python scripts/modules/06_run_rule_evidence_state_fusion.py
python scripts/modules/07_run_safety_hitl_llm_boundary.py
python scripts/modules/08_run_deterministic_composer.py
```

Module 02 owns the offline static-knowledge lifecycle. Its `approve` action
automatically ingests the approved source and rebuilds candidate KG triples.
Its `process-approved` action supports a repeatable interim rebuild, with
`--confirm-promote` required before processed assets are replaced.

## Numbering rule

The number reflects the review order of the current research prototype:

```text
01 offline knowledge foundation
02 static knowledge refresh
03 SAFE-Router / Safety-Aware Fire Emergency Router
04 KG + GraphRAG evidence grounding
05 dynamic state
06 rule-evidence-state fusion
07 safety + HITL + LLM boundary
08 deterministic natural-language composer + final gate
```

When a new module is inserted into the sequence, shift later numbers forward rather than creating duplicate numbers.

## Folder rule

Do not create per-module folders under `scripts/modules/` for module demo entrypoints. Keep the numbered entrypoint scripts directly in this folder so reviewers can follow the project flow from top to bottom.
