# Demo Guide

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
- selectable Agent Brain mode: `rule_based` or `hybrid_llm`
- request / response crypto status
- audit verification status
- final assistive response preview
- optional LLM-assisted Briefing tab
- `.env`-based SiliconFlow / DeepSeek API configuration
- deterministic fallback when the LLM is unavailable, skipped, failed, or timed out

Suggested manual acceptance checks:

```text
1. Chinese + approve_all=True + use_demo_keys=True + enable_llm_briefing=False
   Expected: final_status = final_assistive_response_ready
   Expected: real_world_execution_allowed = False
   Expected: deterministic final response is available

2. Chinese + approve_all=True + use_demo_keys=True + enable_llm_briefing=True + valid .env
   Expected: LLM status = ok
   Expected: LLM Briefing tab shows generated briefing text
   Expected: deterministic final response remains available

3. enable_llm_briefing=True + missing SILICONFLOW_API_KEY
   Expected: LLM status = skipped
   Expected: reason = Missing SILICONFLOW_API_KEY or LLM_API_KEY.
   Expected: deterministic final response remains available

4. approve_all=False
   Expected: hitl_status = awaiting_human_confirmation
   Expected: final_response_allowed = False

5. Chinese + approve_all=True + use_demo_keys=True + agent_brain_mode=hybrid_llm
   Expected: agent_brain.stage = agent_brain_v2
   Expected: agent_brain.mode = hybrid_llm_analysis
   Expected: Safety Checker still runs after the LLM Agent Brain layer
   Expected: real_world_execution_allowed = False

6. approve_all=True + reject CONFIRM_POWER_ISOLATION
   Expected: final_status = blocked_by_human_review
   Expected: final_response_allowed = False
   Expected: LLM must not override the blocked final status
```

## LLM-assisted Briefing CLI Demo

Before running the LLM demo, create a local `.env` file from `.env.example` and set `SILICONFLOW_API_KEY`.

```powershell
copy .env.example .env
```

Run:

```powershell
python scripts/25_demo_llm_briefing.py
```

Expected output includes two sections:

```text
=== Deterministic Final Response ===
=== LLM-assisted Briefing ===
```

When the LLM call succeeds:

```text
LLM status: ok
```

When the API key is missing:

```text
LLM status: skipped
reason: Missing SILICONFLOW_API_KEY or LLM_API_KEY.
```

When the LLM call times out or fails, the deterministic final response should still be printed.

The LLM-assisted briefing is an auxiliary explanation layer only. It does not authorize real-world execution and does not override Safety Checker, Human-in-the-loop, or deterministic final response.

## LLM Agent Brain Secure Pipeline Demo

`26_demo_llm_agent_brain.py` runs the hybrid Agent Brain v2 in isolation. `27_demo_secure_pipeline_llm_agent_brain.py` verifies the same brain mode inside the complete secure pipeline.

Run the isolated LLM Agent Brain demo:

```powershell
python scripts/26_demo_llm_agent_brain.py
```

Run the complete secure pipeline demo with hybrid LLM Agent Brain and LLM-assisted final briefing:

```powershell
python scripts/27_demo_secure_pipeline_llm_agent_brain.py
```

Expected key outputs when the LLM calls succeed:

```text
agent_pipeline.agent_brain.stage: agent_brain_v2
agent_pipeline.agent_brain.mode: hybrid_llm_analysis
agent_pipeline.agent_brain.llm_status: ok
agent_pipeline.agent_brain.fallback_used: False
agent_pipeline.safety_checker.status: pass_with_human_confirmation
agent_pipeline.final_response_composer.final_status: final_assistive_response_ready
agent_pipeline.llm_briefing.status: ok
agent_pipeline.final_response_composer.real_world_execution_allowed: False
```

If the LLM Agent Brain is skipped, unavailable, or times out, the secure pipeline should still preserve the deterministic Agent Brain schema and continue through Safety Checker, Human-in-the-loop, and Final Response Composer. The LLM Agent Brain must not rewrite `candidate_actions`, `blocked_actions`, or `missing_confirmations`.

## Basic Behavior Demo

```powershell
python scripts/10_demo_behavior.py "Shopping mall A third-floor electrical room fire, heavy smoke, possible trapped occupants, east evacuation route blocked."
```

Expected output includes structured incident facts, router decision, risk level, matched rules, evidence chunks, tool results, stale warnings, and human confirmation flags.

## Agent Brain Demo

```powershell
python scripts/14_demo_agent_brain.py
```

Expected output includes candidate actions, prohibited actions, evidence references, dynamic state, and confirmation tasks.

## Response Composer Demo

```powershell
python scripts/15_demo_response_composer.py
```

Expected output includes a structured assistive briefing before final safety gating.

## Safety Checker Demo

```powershell
python scripts/16_demo_safety_checker.py
```

Expected output includes safety status and required human confirmations.

## Human-in-the-loop Demo

```powershell
python scripts/17_demo_human_in_the_loop.py
```

Expected output includes HITL status such as `awaiting_human_confirmation`, `human_confirmed`, or `rejected_or_needs_revision`.

## Final Response Demo

```powershell
python scripts/18_demo_final_response.py --approve-all
```

Expected output includes:

```text
final_status: final_assistive_response_ready
real_world_execution_allowed: False
```

## Crypto Auth Demo

```powershell
python scripts/20_demo_crypto_auth.py
python scripts/21_demo_crypto_auth_v1_1.py
```

Expected output includes valid signatures, successful decrypt/verify paths, and tamper-detection examples.

## Audit Demo

```powershell
python scripts/22_demo_audit_log.py
```

Expected output includes an audit chain verification result and tamper-evident failure examples.

## Key Management Demo

```powershell
python scripts/24_demo_key_manager.py
```

Expected output includes demo identity material and public key registry information.

## Secure Full Pipeline

```powershell
python scripts/23_demo_secure_full_pipeline.py --approve-all --use-demo-keys --init-demo-keys
```

Expected key outputs:

```text
request_valid: True
response_valid: True
audit_valid: True
final_status: final_assistive_response_ready
real_world_execution_allowed: False
```

## One-command Showcase

```powershell
python scripts/showcase_secure_pipeline.py
```

This runs the secure pipeline with persisted demo keys and simulated human approval.

## Rejected Human Confirmation Mode

```powershell
python scripts/23_demo_secure_full_pipeline.py --approve-all --reject CONFIRM_POWER_ISOLATION
```

Expected key outputs:

```text
hitl_status: rejected_or_needs_revision
final_status: blocked_by_human_review
final_response_allowed: False
```
