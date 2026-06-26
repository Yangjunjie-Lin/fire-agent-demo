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
- request / response crypto status
- audit verification status
- final assistive response preview

Suggested manual acceptance checks:

```text
1. Chinese + approve_all=True + use_demo_keys=True
   Expected: final_status = final_assistive_response_ready

2. English + approve_all=True + use_demo_keys=True
   Expected: English UI shell and unchanged pipeline result

3. approve_all=False
   Expected: hitl_status = awaiting_human_confirmation

4. approve_all=True + reject CONFIRM_POWER_ISOLATION
   Expected: final_status = blocked_by_human_review
```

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
