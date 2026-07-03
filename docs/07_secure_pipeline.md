# Secure Fire Emergency Agent Pipeline

> Migration note: the current Chinese safety boundary summary is [docs/zh-CN/03-运行测试与下一步计划.md](zh-CN/03-运行测试与下一步计划.md). The older secure-chain note is archived at [docs/zh-CN/archive/old_phase_docs/04-安全链路.md](zh-CN/archive/old_phase_docs/04-安全链路.md). This file is kept as the original secure pipeline note.

## 1. Purpose

This document describes the secure pipeline layer of the fire emergency agent demo.

The secure pipeline combines:

- Crypto Auth v1.1
- Key Management v1
- Agent safety pipeline
- Human-in-the-loop
- Final Response Composer
- Audit Layer v1

The goal is not to authorize real-world emergency execution, but to demonstrate a secure, auditable, human-gated emergency decision-support workflow.

## 2. End-to-end flow

```text
Operator
  -> sign with operator private key
  -> encrypt with system public key

System
  -> decrypt with system private key
  -> verify with operator public key
  -> run agent pipeline
  -> run Safety Checker
  -> run Human-in-the-loop
  -> compose final assistive response
  -> sign with system private key
  -> encrypt with operator public key

Operator
  -> decrypt with operator private key
  -> verify with system public key
```

## 3. Key Management v1

Key Management v1 provides demo-level persisted key material.

Default key directory:

```text
.demo_keys/
```

Generated identities:

```text
operator_demo
fire_agent_system
```

Each identity has:

```text
<identity>_private.pem
<identity>_public.pem
```

The public key registry is:

```text
.demo_keys/public_key_registry.json
```

The registry contains public key material and fingerprints only. Private keys are not included.

## 4. Crypto Auth v1.1

Crypto Auth v1.1 uses a sign-then-encrypt flow.

The sender first signs the payload with its private key. Then the signed envelope is encrypted for the recipient.

Algorithms used in this demo:

```text
Signature: RSA-PSS-SHA256
Key wrapping: RSA-OAEP-SHA256
Content encryption: AES-256-GCM
Combined label: RSA-OAEP-SHA256+A256GCM
```

Crypto Auth v1.1 provides:

- sender authentication
- recipient-only decryption
- payload integrity
- ciphertext tamper detection

## 5. Agent safety pipeline

After request verification, the system runs the agent pipeline:

```text
behavior pipeline
agent_brain
response_composer
safety_checker
human_in_the_loop
final_response_composer
```

The final response is only generated when the human gate allows it.

Even when a final response is generated:

```text
real_world_execution_allowed = False
```

## 6. Audit Layer v1

Audit Layer v1 records key stages as hash-chain audit events.

Each event records:

```text
event_id
timestamp
stage
actor
action
input_hash
output_hash
previous_event_hash
event_hash
metadata
```

The audit chain is tamper-evident. If any event is modified, verification fails.

## 7. Main demo command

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

For a shorter one-command showcase, run:

```powershell
python scripts/showcase_secure_pipeline.py
```

## 8. Safety boundary

This project is a research demo. It does not authorize real-world emergency execution. Final decisions must remain with authorized human responders or commanders.
