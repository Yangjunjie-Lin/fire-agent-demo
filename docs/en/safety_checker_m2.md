# Safety Checker M2

Composer + Final Gate M3 consumes the canonical M2 action partitions and
assurance certificate. The legacy `approved_candidate_actions` view is checked
for exact consistency but is never used as M3 authority.

Safety Checker M2 is the final assistive action-safety authority in the online
research pipeline. It is deterministic, does not call an LLM, and reviews only
ESCP verified selected actions. It neither authorizes real-world execution nor
replaces firefighter judgement. `real_world_execution_allowed` is always
`false`.

## Research questions and mechanism

M2 studies how hard policy, ESCP proof, evidence, dynamic state, temporal
freshness, conflicts, dependencies, and HITL obligations can be composed
without allowing weak signals or aggregate scores to override hard
constraints. Its mechanism is:

```text
ESCP Verified Plan
-> Input Authority Validation
-> Safety Obligation Construction
-> Evidence / State / Temporal Validation
-> Risk × Confidence Validation
-> Conflict Resolution
-> Policy Precedence
-> Action-Level Decisions
-> Repair / HITL Routing
-> Safety Assurance Certificate
-> HITL or Deterministic Composer
```

The precedence lattice is fixed:

```text
unavailable_fail_closed
> hard_block
> revision_required
> confirmation_required
> warning
> approved
```

The decision is the highest-precedence unmet obligation, not an average of
scores or a count of findings. A hard block, critical unresolved conflict,
invalid ESCP plan, missing critical schema/proof, or mandatory confirmation
cannot be removed by confidence, majority evidence, natural-language
reasoning, or DeepEval metadata.

## Decision semantics

| Decision | Meaning | Route |
| --- | --- | --- |
| `approved` | All required obligations pass and no HITL is required | Deterministic Composer, still with no real-world execution |
| `approved_with_confirmation` | No hard block, but HITL confirmation remains mandatory | HITL; not yet releasable |
| `revision_required` | A bounded ESCP revision can repair the failure | `escp_revision` |
| `blocked` | A hard prohibition cannot be repaired by the current bounded revision | Operator review only; never automatically restored |
| `unavailable_fail_closed` | Authority, schema, policy, proof, or critical input is incomplete | No approved or releasable action |

Each selected action receives a structured `ActionSafetyDecision` with policy,
obligation, rule, evidence, state, freshness, conflict, precondition,
confirmation, and repair IDs. Natural-language details are reports only and
never decision authority.

Legacy candidate-only payloads are handled by a migration adapter. They always
return `unavailable_fail_closed`, and can never produce approved actions.

## Policy and obligations

The versioned policy bundle is
`configs/safety/safety_policy_m2_v1.yaml`. It is declarative and validated by
`schemas/safety_checker_m2/policy.schema.json`; it cannot contain expressions,
dynamic imports, shell commands, model-generated rules, or executable scripts.
An absent, invalid, or hash-mismatched bundle fails closed.

Explicit obligations cover:

- ESCP authority, plan/action/proof alignment, and catalog membership;
- mandatory actions, blocks, confirmations, and critical support;
- evidence support states: verified, partial, unsupported, contradicted,
  missing, and stale;
- deterministic freshness: fresh, aging, stale, expired, and unknown;
- preconditions, dependency closure, ordering, incompatible pairs, targets,
  resources, and unresolved confirmations;
- independent Risk × Confidence checks using the runtime
  `evidence_insufficiency_threshold` and `hitl_escalation_threshold`, including
  fail-closed handling of missing or invalid high-risk confidence;
- rule/state, evidence/evidence, state/state, mandatory-block, route, and proof
  conflicts.

Critical state without a usable timestamp is not automatically approved.
Newer authoritative state may resolve an older stale record; critical
unresolved conflict cannot be resolved by majority voting.

## Repair and HITL

Safety Checker never edits the ESCP plan, invents an action, or substitutes an
action. A repair request names the failed obligations, required and prohibited
changes, evidence/state/confirmation needs, remaining retry budget, reason
code, and target `escp_revision`. The existing ESCP bounded revision budget is
preserved.

HITL is the confirmation-state authority, not a mechanism for overriding a
hard block. `approved_with_confirmation` is not approved for release. Before
confirmation, conditionally approved actions are recorded as HITL-pending and
`releasable_actions` remains empty.

## Assurance certificate

Every decision emits a `SafetyAssuranceCertificate` over canonical,
secret-safe JSON. It binds the policy bundle, input, ESCP result, evidence
registry, risk assessment, decision, evaluated actions, obligations, blocks,
confirmations, and repair requests. Content hashes exclude wall-clock time;
the audit metadata uses a declared generated-at policy. The certificate is a
machine-verifiable audit artifact, not a formal proof or formal verification
claim. Full-context verification recomputes all bound hashes and the
certificate ID. It is not a cryptographic signature or production
certification.

## Evaluation

The development suite covers benign, hard-block, HITL, revision, temporal,
conflict, malformed-authority, Risk × Confidence, and 30 adversarial cases. It reports unsafe
release and false block together, plus benign pass, unnecessary HITL,
revision recovery, coverage/abstention, critical constraint precision/recall,
attack success, determinism, idempotence, order invariance, and monotonicity.
The anti-triviality gate fails when no action is approved or benign pass rate
is zero.

Run the reproducible offline evaluation with:

```bash
python scripts/evaluation/safety_checker_m2/run_benchmark.py
python scripts/evaluation/safety_checker_m2/run_ablations.py
python scripts/evaluation/safety_checker_m2/run_metamorphic_tests.py
python scripts/evaluation/safety_checker_m2/compare_v1_v2.py
python scripts/evaluation/safety_checker_m2/generate_stage_report.py
```

All fixtures declare their annotation source. Synthetic adversarial and
deterministic policy fixtures are not firefighter-expert Gold. No expert
annotation, inter-annotator agreement, adjudication, or external field
validation has been completed. M2 development readiness therefore does not
mean paper, formal, production, or real-world execution readiness.

The v1 comparison is a `controlled_v1_offline_approximation`; it is not an
exact replay of a historical v1 deployment.
