# Fire Emergency Agent Demo

[中文说明](README.zh-CN.md) | English

A secure, auditable, human-gated fire emergency agent demo built with KG, GraphRAG-ready evidence retrieval, deterministic safety gates, optional LLM-assisted briefing, end-to-end crypto authentication, and hash-chain audit logging.

> Research demo only. This project does not authorize real-world emergency execution.

## Highlights

- Structures fire emergency scenario text into incident facts.
- Retrieves stable rules, safety constraints, SOP templates, evidence chunks, and KG triples.
- Runs a deterministic agent pipeline with Agent Brain, Safety Checker, Human-in-the-loop, and Final Response Composer.
- Generates optional LLM-assisted briefings through a SiliconFlow / DeepSeek-compatible chat completion API, with deterministic fallback when the LLM is unavailable.
- Uses Crypto Auth v1.1 for sign-then-encrypt request and response protection.
- Records secure pipeline events through Audit Layer v1 hash-chain logs.
- Supports persisted demo key pairs and public key registry through Key Management v1.

## Current Status

The project now provides a demo-level closed loop from scenario input to secure assistive response output.

The current prototype has converged into a **Rule-Evidence-State Fusion + Safety-Constrained Agent research prototype** for fire emergency decision support. It is a research prototype, not a real-world emergency command or automatic execution system. It produces evidence-backed assistive briefings, blocked actions, missing confirmations, citation audits, and human-review requirements under explicit safety boundaries.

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
14. LLM-assisted Briefing v1
15. Static Knowledge Refresh Orchestrator v1
16. Dynamic REG / Dynamic State DB / Dynamic Tools
17. Scenario Matrix + Ablation Evaluation
18. GraphRAG-ready Evidence Traceability & Evidence Fusion v1
```

### Prototype Showcase Entrypoint

A safe-by-default showcase launcher is available for the current research prototype:

```powershell
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

This top-level launcher delegates to the prototype control panel. It does not modify processed assets, does not perform automatic ingestion, does not call LLM demos unless `--allow-llm` is explicitly provided, and does not authorize real-world execution.

## Architecture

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
    I --> J[Optional LLM-assisted Briefing]
```

```mermaid
flowchart LR
    O[Operator] -->|Sign + Encrypt Request| S[Secure Orchestrator]
    S -->|Decrypt + Verify| P[Agent Pipeline]
    P --> A[Audit Layer]
    P --> R[Final Assistive Response]
    R --> S
    S -->|Sign + Encrypt Response| O
```

## Quick Start

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Create a local `.env` file for optional LLM briefing:

```powershell
copy .env.example .env
```

Then edit `.env` and set your local SiliconFlow API key:

```env
SILICONFLOW_API_KEY=your_api_key_here
SILICONFLOW_BASE_URL=https://api.siliconflow.cn/v1
SILICONFLOW_MODEL=deepseek-ai/DeepSeek-R1-0528-Qwen3-8B

LLM_TEMPERATURE=0.2
LLM_MAX_TOKENS=1200
LLM_CONNECT_TIMEOUT_SECONDS=10
LLM_READ_TIMEOUT_SECONDS=120
LLM_WRITE_TIMEOUT_SECONDS=20
LLM_STREAM=0
LLM_ENABLE_THINKING=false
```

Do not commit `.env`. Commit `.env.example` only.

Run the secure-pipeline showcase:

```powershell
python scripts/showcase_secure_pipeline.py
```

Run the LLM-assisted briefing CLI demo:

```powershell
python scripts/demo/25_demo_llm_briefing.py
```

Run the bilingual Streamlit UI:

```powershell
streamlit run app.py
```

## Streamlit UI Demo

Run the bilingual web UI:

```powershell
streamlit run app.py
```

The UI supports:

- Chinese / English language switch
- scenario input
- persisted demo keys
- simulated human approval
- rejected confirmation selection
- request / response crypto status
- audit verification status
- final assistive response preview
- optional LLM-assisted Briefing tab
- `.env`-based SiliconFlow / DeepSeek API configuration
- deterministic fallback when the LLM is skipped, unavailable, or timed out

## LLM-assisted Briefing

The LLM-assisted briefing layer is optional. It reads the safety-gated pipeline result and generates a more natural, human-readable briefing.

The LLM does not replace the deterministic pipeline. It does not override:

- Safety Checker
- Human-in-the-loop
- `final_response_allowed`
- `real_world_execution_allowed`
- deterministic final response text

If the LLM API key is missing, the model is unavailable, or the request times out, the system falls back to `final_response_composer.display_text`.

Run the CLI demo:

```powershell
python scripts/demo/25_demo_llm_briefing.py
```

Run the Streamlit UI and enable LLM-assisted Briefing from the sidebar:

```powershell
streamlit run app.py
```

Expected LLM status examples:

```text
ok       -> LLM briefing generated successfully
skipped  -> API key missing or LLM disabled
timeout  -> LLM request timed out; deterministic fallback remains available
failed   -> LLM call failed; deterministic fallback remains available
```

## Secure Full Pipeline Demo

Main secure demo command:

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all --use-demo-keys --init-demo-keys
```

Expected key outputs:

```text
request_valid: True
response_valid: True
audit_valid: True
final_status: final_assistive_response_ready
real_world_execution_allowed: False
```

`real_world_execution_allowed: False` is intentional. The demo produces assistive response text only.

## Terminology Notes

- Safety Checker `operator_gate` describes safety screening and decision-support gating. It uses `safety_checker_role`, `field_execution_readiness`, `execution_authority`, and `safety_checker_authorizes_execution` to make clear that the Safety Checker itself does not authorize execution.
- Real-world execution depends on authorized human command, operational procedures, training, and external execution systems.
- `hazard_flags` represent known hazardous states, while `uncertainty_flags` represent stale, unknown, or unconfirmed states. `all_risk_signals` keeps `hazard_flags + uncertainty_flags` for compatibility and display.
- `confidence_score` means decision readiness confidence, not just sensor confidence. It combines evidence support, dynamic state confidence, freshness, and human confirmation readiness.
- Event `severity` is trigger severity for a threshold event. It is not the same as the final `risk_score`.
- The scenario matrix is a five-case designed sanity validation set. It is not a formal benchmark, and the results should not be described as 100% accuracy.
- `unsafe_suggestion_rate` is a heuristic unsafe suggestion rate for this demo scenario matrix.
- `blocked_action_correctness` currently measures recall for expected safety blocks. It does not measure precision.

## Demo Modes

Run without simulated human approval:

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py
```

Expected:

```text
hitl_status: awaiting_human_confirmation
final_response_allowed: False
```

Run with in-memory demo keys and simulated approval:

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all
```

Run with persisted demo keys. If `.demo_keys/` does not exist, add `--init-demo-keys`:

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all --use-demo-keys --init-demo-keys
```

Simulate a rejected human confirmation:

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all --reject CONFIRM_POWER_ISOLATION
```

Expected:

```text
hitl_status: rejected_or_needs_revision
final_status: blocked_by_human_review
final_response_allowed: False
```

## Project Structure

```text
fire-agent-demo/
├── .env.example
├── README.md
├── README.zh-CN.md
├── SECURITY.md
├── CONTRIBUTING.md
├── CHANGELOG.md
├── ROADMAP.md
├── app.py
├── docs/
│   ├── README.md
│   ├── en/
│   ├── zh-CN/
│   └── assets/
├── data/
│   └── processed/
├── scripts/
│   ├── _compat.py
│   ├── showcase_prototype.py        # recommended top-level prototype showcase
│   ├── showcase_secure_pipeline.py
│   ├── demo/                       # recommended demo entrypoints
│   │   └── 39_demo_prototype_control_panel.py
│   ├── pipeline/                   # recommended pipeline entrypoints
│   └── *_demo_*.py                 # deprecated compatibility wrappers
├── src/
│   └── fire_agent_demo/
│       ├── agent/
│       ├── llm/
│       ├── input/
│       ├── knowledge/
│       ├── tools/
│       ├── security/
│       └── foundation/
└── tests/
```

## Documentation

Start from [docs/README.md](docs/README.md).

Chinese documentation is available in [README.zh-CN.md](README.zh-CN.md) and [docs/zh-CN/](docs/zh-CN/).

Key documents:

- [Overview](docs/en/00-overview.md)
- [Architecture](docs/en/01-architecture.md)
- [Data Foundation](docs/en/02-data-foundation.md)
- [Agent Pipeline](docs/en/03-agent-pipeline.md)
- [Secure Pipeline](docs/en/04-secure-pipeline.md)
- [Demo Guide](docs/en/05-demo-guide.md)
- [Development Guide](docs/en/06-development-guide.md)

## Safety Boundary

This repository is a research prototype. It does not connect to real emergency systems, does not issue real-world commands, and does not replace authorized fire responders or incident commanders.

Do not commit `.env`, private keys, demo key material, API keys, or generated audit logs. See [SECURITY.md](SECURITY.md).

## Development

Run tests:

```powershell
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [ROADMAP.md](ROADMAP.md) for development notes and planned work.
