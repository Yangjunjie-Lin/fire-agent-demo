# Repair Verification and Lifecycle v1

## Authority-preserving gate order

Every candidate, including `NO_REPAIR_REQUIRED`, passes this fixed order:

```text
MARP schema/catalog/hard constraints
-> existing ESCP plan verification
-> existing Safety Checker
-> existing HITL receipt/confirmation
-> existing Composer
-> existing Final Gate
```

MARP and CP-SAT are proposal mechanisms. They cannot override any denial or
pending fact. Unknown state/evidence, missing proof, Safety denial, pending
HITL, or non-release Final Gate status prevents `REPAIR_ACCEPTED`.

## Explicit outcomes

- `REPAIR_FOUND_VERIFICATION_PENDING`: refresh/acquisition or another
  verification fact is unresolved; no PlanVersion is created.
- `REPAIR_FOUND_HITL_PENDING`: a required receipt is unresolved; no
  PlanVersion is created.
- `NO_FEASIBLE_REPAIR`, `SOLVER_TIMEOUT`, `INVALID_INPUT`, `FAIL_CLOSED`, and
  `BLOCK_ONLY`: audit only; no plan/certificate lifecycle.
- `REPAIR_ACCEPTED`: all existing authorities accepted and release eligibility
  is true; lifecycle compilation may begin.

## Accepted transaction

Only after acceptance, the service compiles in memory and atomically persists:

1. a new PlanVersion with parent, event, problem, solution, edit, and cost
   lineage;
2. one new canonical Dependency Compilation record and its candidates;
3. new PlanDependencies for the new PlanVersion;
4. new verified certificates and CertificateDependency links;
5. a complete new ACTAH snapshot;
6. MARP problem/run/candidate/solution/verification audit records;
7. plan-created, repair-accepted, and certificate-issued events.

An injected failure at any checkpoint rolls back the whole transaction.
Duplicate deterministic repair runs are idempotent. Migration 006 makes MARP
history append-only.

## Certificate lineage

New certificates bind only to the new PlanVersion and carry
`supersedes_certificate_id`, original PlanVersion, event, and repair-run
provenance when a corresponding old certificate exists. A revoked old
certificate is never restored or updated to verified. Certificate preservation
in the objective is only a potential until this compilation succeeds.

## Safety boundary

The code performs no real-world action and does not alter the online pipeline.
Persistence is available only through the explicit offline assurance service.
Final Gate remains the sole release decision consumed by the lifecycle.
