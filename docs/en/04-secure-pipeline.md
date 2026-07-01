# Secure Pipeline

## Purpose

The secure pipeline demonstrates an authenticated, encrypted, audited, and human-gated emergency decision-support workflow.

It is supporting infrastructure for the research prototype. It is not GraphRAG evidence, not Agent reasoning, and not real-world execution authority.

It combines:

- Crypto Auth v1.1
- Key Management v1
- Agent safety pipeline
- Human-in-the-loop
- Final Response Composer
- Audit Layer v1
- Secure Full Pipeline Orchestrator

## End-to-end Flow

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

## Crypto Auth v1 vs v1.1

Crypto Auth v1 demonstrates request and response signatures.

Crypto Auth v1.1 extends this to sign-then-encrypt:

1. The sender signs the payload with its private key.
2. The signed envelope is encrypted for the recipient.
3. The recipient decrypts the envelope.
4. The recipient verifies the sender signature.

Algorithms used in this demo:

```text
Signature: RSA-PSS-SHA256
Key wrapping: RSA-OAEP-SHA256
Content encryption: AES-256-GCM
Combined label: RSA-OAEP-SHA256+A256GCM
```

Crypto Auth v1.1 provides demo-level:

- sender authentication
- recipient-only decryption
- payload integrity
- ciphertext tamper detection

## Key Management v1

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

## Audit Layer v1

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

If any event is modified, verification fails.

## Secure Orchestrator v1

The secure orchestrator connects key management, request crypto verification, the agent safety pipeline, response crypto protection, and audit verification.

Main command:

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all --use-demo-keys --init-demo-keys
```

One-command showcase:

```powershell
python scripts/showcase_secure_pipeline.py
```

This is the secure pipeline showcase only. The full research prototype showcase is:

```powershell
python scripts/showcase_prototype.py --run full
```

Expected key outputs:

```text
request_valid: True
response_valid: True
audit_valid: True
final_status: final_assistive_response_ready
real_world_execution_allowed: False
```

## Why Real-world Execution Is Always False

This project is a research demo. It can generate assistive text, evidence summaries, safety warnings, and audit records. It must not authorize evacuation, dispatch, entry, suppression, power isolation, or any other real-world emergency execution.

Final decisions must remain with authorized human responders or commanders.
