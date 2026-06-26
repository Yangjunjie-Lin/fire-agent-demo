# Data Foundation

## Purpose

The data foundation turns fire regulations, policies, SOPs, cases, and mock dynamic state into local, traceable assets that can be called by the agent.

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

Current counts:

```text
stable_rule_count: 250
safety_constraint_count: 120
sop_template_count: 100
```

### 4B Fire KG + GraphRAG-ready Evidence

```text
data/processed/4B_fire_kg_graphrag/
├── evidence_chunks.jsonl
├── entities.jsonl
├── relations.jsonl
├── triples.jsonl
├── kg_metadata.json
└── processed_quality_report.json
```

Current counts:

```text
evidence_chunk_count: 1603
entity_count: 90
relation_count: 6
triple_count: 359
```

Source type counts:

```text
case: 221
regulation: 1126
sop: 256
```

Language counts:

```text
zh: 292
mixed: 2
en: 1309
```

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

Dynamic data is local mock state. Each dynamic fact should preserve snapshot, confidence, and freshness information so stale data can trigger safety warnings and human confirmation.

## Build Commands

```powershell
python scripts/pipeline/00_ocr_scanned_pdfs.py
python scripts/pipeline/run_data_pipeline.py
python scripts/pipeline/06_validate_clean_corpus.py
python scripts/pipeline/07_build_processed_data.py
```

Compatible legacy entrypoints are also kept under `scripts/*.py`.

## Multilingual Strategy

The project uses one unified evidence database and one Fire KG. Original chunks keep language labels. Machine translation, if added, should be treated as cache or display support, not as new evidence.

High-risk recommendations must trace back to original evidence chunks and page/source metadata.

## Data Limits

Rules, constraints, SOP templates, entities, relations, and triples are demo assets and may still require human review before they can be treated as validated operational knowledge.
