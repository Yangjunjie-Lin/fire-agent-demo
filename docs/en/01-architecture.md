# Architecture

The current canonical architecture documentation is maintained in Chinese under `docs/zh-CN/01-系统架构.md`.

This English page is kept only as a lightweight reference and should not be treated as the current mainline documentation.

## Mainline Summary

```text
Scenario / Dataset Input
-> Offline Knowledge Foundation
-> KG / GraphRAG-ready Evidence
-> Dynamic REG / Dynamic State
-> Rule-Evidence-State Fusion
-> Risk / Confidence Assessment
-> Safety Checker + HITL Boundary
-> Deterministic Response / Bounded Briefing
-> Evaluation Record
-> Scenario Matrix / Ablation / Report
```

## Current Entrypoints

```text
scripts/_core_pipeline.py
scripts/modules/
scripts/integration/
scripts/evaluation/
```

## Test Entrypoints

```text
tests/modules/
tests/integration/
tests/evaluation/
```

## Boundary

```text
research pipeline execution enabled
external operational execution disabled
```

LLM briefing is optional and cannot make final decisions. Safety Checker and HITL cannot be bypassed.
