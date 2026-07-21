# Certificate Compilation Semantics v1

Prompt 3 creates initial offline assurance records from existing deterministic
outputs. It does not create a second verifier and does not sign formal proofs.
Prompt 2's `AssuranceCertificate` values `ACTION` and `PLAN` are the persisted
names for the semantic types `ACTION_ASSURANCE` and `PLAN_ASSURANCE`.

## Authority priority

1. ESCP verification establishes plan/action selection and support alignment.
2. Deterministic Safety Assurance establishes action safety and policy status.
3. HITL establishes confirmation state; a requirement is never confirmation by
   itself.
4. Final Gate establishes release visibility and eligibility.
5. Agent Brain is retained only as candidate/trace provenance and can never issue
   a certificate.

A later adapter layer cannot upgrade a lower-authority result. Safety deny,
HITL rejection/pending, Final Gate deny, catalog/order violations, stale or
conflicted critical state, blocked/forbidden actions and missing critical
dependencies remain non-releasable.

## Action-level certificate

One `ACTION` certificate is compiled per normalized PlanStep. It binds the
action and step to its scoped PlanDependency records plus plan-scope resource,
authority and release obligations. `VERIFIED` requires ESCP plan validity,
Safety approval/conditional approval with completed HITL, no failed/unknown
scoped dependency and no Final Gate deny. Missing information is
`INCOMPLETE`; explicit failed safety/dependency/release conditions are
`INVALID`.

Action certificates may be `VERIFIED` while `release_eligibility=NOT_ELIGIBLE`
if Final Gate output is absent. This preserves release authority in Final Gate.

## Plan-level certificate

One `PLAN` certificate binds the complete PlanVersion and all PlanDependencies.
It records action certificate IDs, mandatory/forbidden/blocked results,
preconditions, ordering, stale/conflict checks, HITL results, verifier outputs,
dependency compilation status and a Final Gate reference. It cannot be created
as release eligible by copying a Final Gate boolean.

`release_eligibility=ELIGIBLE` requires `VERIFIED` plus an explicit existing
Final Gate released/released-with-disclosures result. The field is an assurance
record, not a new release authority.

## Proof payload schema

`proof_payload` uses `a-cham-initial-proof-v1` and contains only stable fields:

```text
plan_version_id, snapshot_id
verified_action_ids, failed_action_ids, action_certificate_ids
dependency_ids, critical_dependency_ids, missing_dependency_ids
critical_missing_dependencies
mandatory_action_results, forbidden_action_results, blocked_action_results
precondition_results, stale_state_results, contradiction_results
hitl_results, ordering_results, verifier_results, final_gate_reference
critical_failed_dependency_ids, provenance
```

No API key, raw prompt, chain-of-thought or arbitrary runtime object is stored.
Failure dependencies remain in the payload and in `CertificateDependency`.

## Lifecycle and reissue

The service emits `CERTIFICATE_ISSUED`, `CERTIFICATE_INCOMPLETE` or
`CERTIFICATE_REJECTED` according to the deterministic result. It does not emit
revocation, invalidation propagation, repair or mode-selection events. Prompt 2
one-way revocation remains the only mutation path; a future verification must
create a new certificate rather than revive an old one.

## Deferred boundary

No certificate dependency closure, stale-certificate propagation, selective
verification, ACTAH graph reasoning or cache reuse is implemented here. Those
are `DEFERRED_TO_PROMPT_4`, `DEFERRED_TO_PROMPT_5`, `DEFERRED_TO_PROMPT_6` and
later.
