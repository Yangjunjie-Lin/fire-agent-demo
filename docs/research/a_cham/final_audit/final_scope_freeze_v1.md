# Final Scope Freeze v1

## Unique research question

Can a safety-bounded planning pipeline maintain action-level assurance under
temporal changes to heterogeneous evidence and operational state, soundly
invalidate affected plans, restore the minimum assurance needed for a safe
decision, and re-verify only the affected portion without stale-certificate or
unsafe-release survival?

## Frozen research objects

- Contributions: ACTAH; A-CHAM; four formal properties; DAP-Bench.
- Properties: Sound Invalidation; No Stale Plan Persistence; Repair Soundness;
  Incremental-Full Equivalence.
- Modes: `NO_OP`, `LOCAL_REPAIR`, `GLOBAL_REPLAN`, `IMMEDIATE_SAFE_BLOCK`.
- MARP costs: Action Edit, New Action, Evidence Acquisition, State Refresh,
  HITL, Re-verification, Certificate Loss, Residual Risk.
- Domains: Fire Emergency Response, Industrial Incident Response, Data Center
  Fault Response. Robotics Fault Response is not retained.
- RQs: RQ1 Dependency/ACTAH; RQ2 Invalidation/Stale Plan Prevention; RQ3
  Mode/Repair; RQ4 Selective Re-verification.

## Canonical method and architecture

```text
ACTAH -> Dependency Compilation -> Sound Invalidation
      -> Assurance-Aware Mode Selection -> Minimum Assurance Restoration
      -> Selective Re-verification -> DAP-Bench
      -> Strong Baselines and Formal Evaluation
```

```text
Scenario Input -> SAFE-Router -> Rule/Evidence/State/Context Fusion
-> Risk Assessment -> Agent Brain -> ESCP
-> Deterministic Safety Assurance Engine -> Human Confirmation Gate
-> Proof-Carrying Composer -> Release Assurance Gate
```

Pipeline Supervisor schedules only. Evaluation and Resource Refresh are separate
control planes. A-CHAM services are offline research-assurance services and do
not become a new online top-level stage.

## Scope boundary

In scope: versioned contracts, ACTAH, dependency compilation, invalidation,
four-mode selection, MARP, selective re-verification, DAP-Bench, deterministic
oracles, baselines, statistics, and offline artifact reproduction.

Out of scope: real-world actuation; production readiness; autonomous command;
online assurance persistence; a second decision LLM; a fifth mode/property/RQ;
a ninth MARP cost; a fourth domain; action-catalog business changes; claims of
universal optimality or safety outside the stated completeness/verifier
assumptions.

`real_world_execution_allowed=false` and `allow_persist=false` remain mandatory
for the online runtime and all benchmark runs. Local explicit research-database
persistence is permitted only inside the offline artifact boundary.

## No-scope-expansion declaration

Prompt 11 adds no Agent, mode, cost, domain, property, RQ, contribution, or
top-level stage. The only runtime behavior change is fail-closed enforcement of
the already frozen `agent_brain` transport caller. Other changes repair direct
script bootstrapping and add audit evidence.

