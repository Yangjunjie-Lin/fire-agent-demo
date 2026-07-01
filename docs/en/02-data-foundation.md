# Data Foundation

## Purpose

The data foundation turns fire regulations, SOPs, cases, and demo dynamic state into local, traceable assets for the **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype.

It supports evidence-backed decision support. It does not authorize real-world execution.

## Data Lifecycle

```text
data/raw/
-> OCR sidecar
-> data/interim/extracted_text/
-> data/interim/cleaned_chunks/
-> data/interim/cleaned_documents/
-> data/processed/fire_agent.db
-> data/processed/4A_cag_rules/
-> data/processed/4B_fire_kg_graphrag/
-> data/processed/4C_dynamic_tools/
```

## Processed Assets

### 4A Stable Rules

```text
data/processed/4A_cag_rules/
├── stable_rules.jsonl
├── safety_constraints.jsonl
└── sop_templates.jsonl
```

4A provides stable rules, safety constraints, and SOP templates for rule matching, Agent Brain, and Safety Checker.

### 4B KG / GraphRAG-ready Evidence

```text
data/processed/4B_fire_kg_graphrag/
├── evidence_chunks.jsonl
├── entities.jsonl
├── relations.jsonl
├── triples.jsonl
├── kg_metadata.json
└── processed_quality_report.json
```

4B provides GraphRAG-ready evidence, evidence chunks, KG triples, graph traces, and citation audit inputs.

### 4C Dynamic Tools

```text
data/processed/4C_dynamic_tools/
├── mock_dynamic_state.json
├── sensor_demo.json
├── building_layout_demo.json
├── route_status_demo.json
├── resource_status_demo.json
├── equipment_status_demo.json
└── tool_registry.json
```

4C is demo dynamic state. Each dynamic fact should preserve status, confidence, observed time, freshness, and source information so stale or uncertain state can trigger Safety Checker / HITL behavior.

## Static Knowledge Refresh

Static Knowledge Refresh is a static knowledge maintenance workflow for source sampling, hash diff, update candidates, review queues, and approved ingestion plan previews.

Use dry-run / no-persist style commands for demos:

```powershell
python scripts/pipeline/08_static_update_sampling.py --no-persist
python scripts/pipeline/09_static_update_review_queue.py --no-llm --no-persist
python scripts/pipeline/10_static_update_ingestion_plan.py --no-persist
```

Safety boundary:

- no automatic ingestion
- no automatic writes to 4A / 4B / 4C processed assets
- AI review is only a review recommendation
- approved ingestion plan is a preview / dry-run
- formal ingestion must remain a separate human-confirmed step

## Build Commands

Use grouped pipeline paths:

```powershell
python scripts/pipeline/00_ocr_scanned_pdfs.py
python scripts/pipeline/run_data_pipeline.py
python scripts/pipeline/06_validate_clean_corpus.py
python scripts/pipeline/07_build_processed_data.py
```

Root-level pipeline scripts are deprecated compatibility wrappers.

## Evidence Boundary

High-risk assistive suggestions should trace back to source chunks, matched rules, graph traces, and source metadata.

`missing evidence` means the local processed assets did not bind evidence to an action. It does not mean no relevant regulation, SOP, or safety constraint exists in the real world.
