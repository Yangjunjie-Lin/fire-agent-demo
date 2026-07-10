# Data Foundation

> Navigation index: [`02-data-and-resources.md`](02-data-and-resources.md). Chinese: [`../zh-CN/02-数据与资源基础.md`](../zh-CN/02-数据与资源基础.md).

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

Static Knowledge Refresh is a static knowledge maintenance workflow for source
sampling, hash diff, update candidates, review queues, approved evidence
ingestion, and deterministic KG rebuilding.

Rebuild approved entity/relation/triple candidates into interim without changing
processed assets:

```powershell
python scripts/modules/02_run_static_knowledge_refresh.py process-approved
```

The standard approval command promotes approved evidence and automatically
rebuilds the full processed KG:

```powershell
python scripts/modules/02_run_static_knowledge_refresh.py approve --candidate-id UPD_xxx --reviewer Junjie
```

Safety boundary:

- no processed write occurs before human approval
- AI review is only a review recommendation
- source approval permits ingestion but does not validate every extracted triple
- generated triples remain candidates for relation-level review
- GraphRAG vector indexes and 4A rules are not rebuilt by this step

## Build Commands

Use the current module entrypoints:

```powershell
python scripts/modules/01_run_offline_knowledge_foundation.py
python scripts/modules/02_run_static_knowledge_refresh.py pending
python scripts/modules/02_run_static_knowledge_refresh.py process-approved
```

## Evidence Boundary

High-risk assistive suggestions should trace back to source chunks, matched rules, graph traces, and source metadata.

`missing evidence` means the local processed assets did not bind evidence to an action. It does not mean no relevant regulation, SOP, or safety constraint exists in the real world.
