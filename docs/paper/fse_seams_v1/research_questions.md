# Frozen research questions

## RQ1 — Assurance representation and compilation

Within the frozen structured finite scope, can ACTAH and the Dependency
Compiler consistently represent dependencies among actions, rules, evidence,
state, HITL, resources, obligations, and certificates?

Metrics: critical-dependency recall, hard-obligation compilation recall, graph
integrity, authority completeness, temporal-validity completeness, and
unresolved critical dependency count.

## RQ2 — Dynamic invalidation and stale-plan prevention

After changes in rules, evidence, state, resources, or HITL, can A-CHAM identify
the affected scope, revoke invalid certificates, and prevent stale-plan
release?

Metrics: critical-impact recall, certificate-revocation correctness, stale-plan
persistence, unsafe release, hard-block recall, and incremental/full critical
mismatch.

## RQ3 — Adaptation and assurance restoration

Can cut/dominator-aware mode selection and MARP choose an appropriate mode and
restore assurance while satisfying every compiled authority constraint?

Metrics: mode macro-F1, unnecessary block/global-replan rates, correct local
repair, repair success, hard-obligation coverage, preserved-plan-step ratio,
and assurance-restoration cost.

## RQ4 — Selective re-verification

Can selective re-verification retain incremental/full agreement while reducing
part of the verification scope?

Metrics: incremental/full agreement, unsafe incremental acceptance,
re-verification scope ratio, proof-fragment reuse, verifier invocation count,
and latency.

Frozen decision: safety agreement is supported; partial scope reduction is
supported; significant latency reduction is not supported; and the 40%
scope/reuse target is not met.

## RQ5 — Expert validity

Do independent domain annotators agree with benchmark labels for mode, hard
block, HITL, and repair acceptability?

Metrics: raw agreement, Cohen's kappa, Krippendorff's alpha, field-level
agreement, and adjudication rate. Current status is
`PENDING_HUMAN_ANNOTATION`; all agreement values remain null until two genuine
independent annotation sets exist.
