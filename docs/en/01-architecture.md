# Architecture

The current architecture is organized around **Rule-Evidence-State Fusion + Safety-Constrained Agent**. It is not a linear RAG chatbot and not an automatic execution agent.

## Overview

```mermaid
flowchart TD
    subgraph OFF["Offline Knowledge Foundation"]
        R["raw regulations / SOP / cases"]
        X["extraction / cleaning / chunking"]
        A4["4A stable rules"]
        B4["4B KG / GraphRAG-ready evidence"]
        SR["static knowledge refresh dry-run / review queue / ingestion plan preview"]
        R --> X --> A4
        X --> B4
        SR -. "candidate / review only; no auto ingestion" .-> A4
        SR -. "candidate / review only; no auto ingestion" .-> B4
    end

    subgraph ON["Online Rule-Evidence-State Fusion"]
        SI["Scenario input"]
        ST["Structured incident"]
        RM["Rule matching"]
        ER["Evidence retrieval"]
        DS["Dynamic State DB / Dynamic Tools"]
        RC["Risk / confidence assessment"]
        AB["Agent Brain"]
        EB["Evidence bundle / citation audit"]
        SC["Safety Checker"]
        HI["HITL"]
        DR["Deterministic Final Response"]
        LB["Optional Constrained LLM briefing"]
        OS["Output Safety Checker"]
        FR["Final display / fallback"]
        SI --> ST
        ST --> RM
        ST --> ER
        ST --> DS
        RM --> RC
        ER --> RC
        DS --> RC
        RC --> AB --> EB --> SC --> HI --> DR
        DR --> FR
        DR -. "optional briefing layer" .-> LB
        LB --> OS --> FR
    end

    subgraph SEC["Supporting Security Infrastructure"]
        CA["Crypto Auth"]
        KM["Key Management"]
        AU["Audit Layer"]
        SP["Secure Full Pipeline"]
        CA --> SP
        KM --> SP
        AU --> SP
    end

    subgraph EV["Evaluation / Admin Preview Layer"]
        EP["Evaluation preview"]
        DL["Data Browser links"]
        VE["evaluation_ablation versioned reporting"]
        FS["Admin Full System Walkthrough"]
        EP --> VE --> FS
        DL --> VE
    end

    A4 --> RM
    B4 --> ER
    SP -. "wraps and audits demo runs" .-> ON
    EV -. "validates and showcases" .-> ON
```

The compact Mermaid asset is also stored as [docs/assets/architecture.mmd](../assets/architecture.mmd).

## Offline Knowledge Foundation

```text
raw regulations / SOP / cases
-> extraction / cleaning / chunking
-> 4A stable rules
-> 4B KG / GraphRAG-ready evidence

static knowledge refresh dry-run / review queue / ingestion plan preview
= candidate / review-only maintenance branch, no auto ingestion
```

Static Knowledge Refresh is a no-auto-ingestion maintenance workflow. It produces candidates, review queues, and dry-run ingestion plans. It does not automatically write 4A / 4B / 4C processed assets.

## Online Rule-Evidence-State Fusion

```text
Scenario input
-> Structured incident
-> Rule matching
-> Evidence retrieval
-> Dynamic State DB / Dynamic Tools
-> Risk / Confidence Assessment
-> Agent Brain
-> Evidence Bundle / Citation Audit
-> Safety Checker
-> HITL
-> Deterministic Final Response
-> Optional Constrained LLM Briefing
-> Output Safety Checker
-> Final Display / Fallback
```

This layer fuses:

- rules and SOP constraints;
- GraphRAG-ready evidence, evidence bundle, and citation audit;
- Dynamic REG, dynamic fireground state, and threshold events;
- risk / confidence assessment and decision-readiness confidence;
- Safety Checker / HITL and constrained LLM briefing.

## Supporting Security Infrastructure

Crypto Auth, Key Management, Audit Layer, and Secure Full Pipeline are supporting infrastructure. They protect and audit demo requests and responses, but they are not GraphRAG evidence, not Agent reasoning, and not execution authority.

## Evaluation / Admin Preview Layer

Scenario Matrix and Ablation Evaluation provide designed-case deterministic validation. They should not be described as a real-world benchmark or deployment-grade accuracy evaluation.

The recommended current integrated demo route is:

```powershell
python scripts/admin/01_admin_control_panel_v2.py --non-interactive --full-system-walkthrough --operator Junjie --admin-password demo-admin --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" --review pending --no-runtime-write
```

The final response remains:

```text
real_world_execution_allowed=False
```
