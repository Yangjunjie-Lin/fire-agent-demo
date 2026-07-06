# Data Assets

This directory separates source evidence, rebuildable offline artifacts, stable
online demo assets, scenario inputs, runtime logs, and source configuration.

```text
data/
+-- raw/          # Original crawler/download outputs and source metadata.
+-- interim/      # Rebuildable offline processing cache.
+-- processed/    # Stable assets read by the online demo pipeline.
+-- examples/     # Scenario matrices and demo/evaluation inputs.
+-- runtime/      # Local run logs and audit traces.
+-- sources/      # Source configuration and watchlists.
```

## Asset Boundaries

`data/raw/` is the original evidence layer. It may contain downloaded PDF, HTML,
TXT, JSONL metadata, and download logs. Treat it as provenance material: do not
delete it casually, but do not rely on it directly in online reasoning.

`data/interim/` is the offline build cache. It contains extraction, OCR,
cleaning, chunking, entity candidates, relation candidates, case summaries, and
static refresh staging outputs. It can be deleted and rebuilt from `data/raw/`
and the pipeline scripts.

`data/processed/` is the stable asset layer for the online demo. Current core
subdirectories are:

```text
4A_cag_rules/          rules, SOP templates, and safety constraints
4B_fire_kg_graphrag/   evidence chunks, entities, relations, and triples
4C_dynamic_tools/      mock dynamic state and tool registry assets
evaluation/            evaluation summaries and exported reports
audit/                 processed-level audit records
```

`data/examples/` stores scenario inputs for demo and evaluation runs. See
`data/examples/README.md` for the current scenario matrix version.

`data/runtime/` stores local execution records such as admin logs, incident
records, and audit traces. Runtime JSONL files are not stable knowledge assets
and should generally stay ignored by git.

`data/sources/` stores source configuration such as static watchlists. It behaves
more like config than generated data, but it remains here to keep the current
pipeline paths stable.

## Pipeline Rules

Online pipeline code should read stable assets from `data/processed/` and
scenario inputs from `data/examples/`.

Offline pipeline code may read `data/raw/`, write rebuildable artifacts to
`data/interim/`, and promote reviewed outputs into `data/processed/` only through
explicit controlled steps.

Runtime code may write logs under `data/runtime/`, but those logs should not be
treated as evidence, rules, KG assets, or evaluation results.
