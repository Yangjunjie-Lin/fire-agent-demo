# Architecture

## Overall Flow

```mermaid
flowchart TD
    A[Scenario Input] --> B[Scenario Parser]
    B --> C[Query Router + Risk Assessor]
    C --> D1[4A Stable Rules]
    C --> D2[4B KG / GraphRAG-ready Evidence]
    C --> D3[4C Dynamic Tools]
    D1 --> E[Agent Brain]
    D2 --> E
    D3 --> E
    E --> F[Response Composer]
    F --> G[Safety Checker]
    G --> H[Human-in-the-loop]
    H --> I[Final Response Composer]
```

The same diagram is also stored as [docs/assets/architecture.mmd](../assets/architecture.mmd).

## Secure Wrapper

```mermaid
flowchart LR
    O[Operator] -->|Sign + Encrypt Request| S[Secure Orchestrator]
    S -->|Decrypt + Verify| P[Agent Pipeline]
    P --> A[Audit Layer]
    P --> R[Final Assistive Response]
    R --> S
    S -->|Sign + Encrypt Response| O
```

The same diagram is also stored as [docs/assets/secure-pipeline.mmd](../assets/secure-pipeline.mmd).

## Layers

| Layer | Path | Responsibility |
| --- | --- | --- |
| Input | `src/fire_agent_demo/input/` | Scenario parsing and incident structuring |
| Agent | `src/fire_agent_demo/agent/` | Router, risk assessor, Agent Brain, response composers, safety gates, secure orchestrator |
| Knowledge | `src/fire_agent_demo/knowledge/` | Stable rule matching, evidence retrieval, KG / GraphRAG-ready expansion |
| Tools | `src/fire_agent_demo/tools/` | Dynamic mock tools, TTL checks, Dynamic KG update |
| Security | `src/fire_agent_demo/security/` | Crypto Auth, Audit Layer, Key Management |
| Foundation | `src/fire_agent_demo/foundation/` | Extraction, cleaning, OCR, database import, candidate KG construction |

## Offline Data Layer

The offline data layer turns regulations, SOPs, cases, and mock dynamic state into processed assets:

```text
data/processed/4A_cag_rules/
data/processed/4B_fire_kg_graphrag/
data/processed/4C_dynamic_tools/
```

## Online Agent Layer

The online layer takes a scenario string, builds structured incident facts, retrieves static and dynamic evidence, produces candidate actions, checks safety constraints, waits for human confirmation when required, and composes a final assistive response.

## Audit Layer

The secure orchestrator writes key stages to hash-chain audit events. The audit chain is tamper-evident: modifying any event breaks verification.
