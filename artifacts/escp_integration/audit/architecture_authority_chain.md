# Architecture authority chain

The preserved deterministic control path is:

```text
Scenario Input
-> Deterministic Input Canonicalization
-> Deterministic SAFE-Router
-> Selected 4A / 4B / 4C
-> Rule-Evidence-State Fusion / Evidence Registry
-> Deterministic Risk Assessment
-> Constrained Agent Brain
-> ESCP Planner & Verifier
-> Deterministic Safety Checker
-> HITL
-> Deterministic Composer
-> Fail-Closed Final Gate
```

Authority contracts:

- `Agent Brain.next_stage = escp`
- `Agent Brain.planning_authority = escp`
- `ESCP.next_stage = safety_checker`
- `Safety Checker.action_authority_source =
  escp_verified_selected_actions`

LLM access is confined to Agent Brain. ESCP verification, Safety Checker,
HITL, Composer, and Final Gate are deterministic. Invalid or exceptional ESCP
results expose no selected or approved actions, require human confirmation,
and fail closed. Real-world execution remains disabled.
