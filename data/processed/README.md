# Processed Data

This directory is the stable asset layer read by the online demo pipeline.

The online path should primarily depend on:

```text
4A_cag_rules/          rules, CAG assets, SOP templates, and safety scaffold
4B_fire_kg_graphrag/   GraphRAG-ready evidence, KG entities, relations, triples
4C_dynamic_tools/      dynamic state tool assets and mock online tool outputs
```

In the online demo, the Supervisor Agent and downstream reasoning stages should
treat `processed/4A`, `processed/4B`, and `processed/4C` as the stable grounding
sources.

Additional processed assets:

```text
audit/                 processed-level audit records
evaluation/            evaluation summaries and exported reports
fire_agent.db          local demo SQLite database, generated/ignored by git
```

## Asset Rules

`4A_cag_rules/` contains stable rule and safety-scaffold assets used by rule
matching and safety checks.

`4B_fire_kg_graphrag/` contains evidence chunks and KG-style evidence assets for
retrieval, graph traces, and citation-backed reasoning.

`4C_dynamic_tools/` contains demo tool registry and mock dynamic state files used
to simulate online state inputs without connecting to field systems.

`evaluation/` stores stable evaluation summaries and reports. Do not mix these
with local runtime logs.

`audit/` is for processed-level audit artifacts. Runtime audit traces belong
under `data/runtime/`.

`fire_agent.db` is a generated local SQLite demo database. It is useful for local
runs but should not be treated as a committed source artifact.

## Promotion Boundary

Changes to processed assets should happen through a controlled refresh, review,
or promote flow. Offline scripts may write candidates under `data/interim/`, but
they should not overwrite stable `4A`, `4B`, or `4C` assets unless the run
explicitly confirms promotion.

Do not treat `data/runtime/` logs, admin incidents, or local audit JSONL files as
processed knowledge assets.
