# Paper scope

## Frozen venue line

The primary line is an FSE/SEAMS-style software assurance and safe-adaptation
paper. The unit of analysis is an admitted change to a structured assurance
state and the lifecycle from dependency invalidation to release gating.

In scope: dynamic assurance maintenance; safe adaptation; plan repair;
certificate revocation and re-issuance; authority preservation; and prevention
of stale-plan release. The method is evaluated only within the frozen action
catalog, dependency vocabulary, event contract, deterministic authority
adapters, and finite benchmark suites documented in
`docs/research/a_cham/final_audit/theory_claim_evidence_matrix_v1.md`.

Out of scope: universal safety, unmodeled real-world causality, production
deployment, online actuation, a machine-checked proof, broad field
generalization, completed expert consensus, and significant efficiency or
state-of-the-art superiority.

## Frozen narrative

1. Compile declared action, rule, evidence, state, HITL, resource, obligation,
   and certificate dependencies into ACTAH.
2. Admit versioned changes and compute a fixed-point invalidation closure while
   preserving valid OR alternatives.
3. Revoke ineligible certificates and deny release of stale plans.
4. Select `NO_OP`, `LOCAL_REPAIR`, `GLOBAL_REPLAN`, or
   `IMMEDIATE_SAFE_BLOCK` from critical-cut, dominator, feasibility, and
   hard-block evidence.
5. Restore hard obligations with MARP, then reuse only eligible proof fragments
   and compare incremental results with the full authority chain.
6. Issue a new certificate only through ESCP, Safety, HITL, and Final Gate.

All discussion must preserve the boundary `real_world_execution_allowed=false`.
