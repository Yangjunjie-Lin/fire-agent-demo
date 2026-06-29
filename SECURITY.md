# Security Policy

This repository is a research demo.

## Sensitive Files

Do not commit:

- `.env`
- `.demo_keys/`
- API keys
- `*.pem`
- `*.key`
- `data/processed/audit/*.jsonl`

The `.env` file may contain local LLM API keys. The `.demo_keys/` directory contains demo private keys when persisted key mode is used. Generated audit logs are runtime artifacts.

## Safety Boundary

The project does not authorize real-world emergency execution. It does not replace authorized responders, incident commanders, or local emergency procedures.

All final decisions must remain with qualified humans.

## Crypto Scope

Crypto Auth v1.1 provides demo-level sign-then-encrypt authentication and encryption:

- Signature: RSA-PSS-SHA256
- Key wrapping: RSA-OAEP-SHA256
- Content encryption: AES-256-GCM

This is a research implementation for demonstrating secure workflow boundaries. It is not a production security implementation.

## Reporting

If you find a security issue in this research code, document the issue with reproduction steps and the affected module. Do not include real private keys, operational secrets, or sensitive incident data in reports.
