# Overview

## Purpose

Fire Emergency Agent Demo is a research prototype for a secure, auditable, human-gated fire emergency decision-support workflow.

The project combines:

- KG and GraphRAG-ready evidence retrieval
- deterministic rule and tool orchestration
- Agent Brain and final response composition
- Safety Checker and Human-in-the-loop gates
- Crypto Auth v1.1 sign-then-encrypt protection
- Audit Layer v1 hash-chain logging
- Key Management v1 demo key material

It is not a production fire command system and does not authorize real-world emergency execution.

## Current Status

Completed modules:

```text
1. Scenario input / perception
2. Information extraction and structuring
3. Query Router + Risk Assessor
4A. CAG / Prefix Cache stable rules
4B. Fire KG + GraphRAG-ready evidence data
4C. Dynamic KG + Tools mock data
5. Agent Brain
6. Response Composer
7. Safety Checker
8. Human-in-the-loop
9. Final Response Composer
10. Crypto Auth v1.1
11. Audit Layer v1
12. Secure Full Pipeline Orchestrator
13. Key Management v1
```

## Core Demo Command

```powershell
python scripts/showcase_secure_pipeline.py
```

Expected key outputs:

```text
request_valid: True
response_valid: True
audit_valid: True
final_status: final_assistive_response_ready
real_world_execution_allowed: False
```

## Safety Boundary

The project only generates assistive response text. It does not connect to real dispatch systems, sensors, building systems, or emergency execution interfaces.

Final decisions must remain with authorized human responders or commanders.
