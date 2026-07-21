# Selective Re-verification Semantics v1

## Contract

The engine consumes an old and a new immutable `AssuranceBundle` containing
PlanVersion, ACTAH, Prompt 5 dependencies, CertificateDependency links,
certificates, invalidation facts, policy/resource/verifier versions, snapshot
compatibility and the existing ESCP/Safety/HITL/Final Gate statuses. It emits a
semantic diff, dependency closure, disjoint scope, reuse decisions, cache audit,
incremental result, independent Full Verification result, equivalence result,
derived certificates and an append-only run record.

`preserve` means the same PlanVersion certificate remains valid in place.
`reuse` means a proof/result fragment is an input to verification of a different
PlanVersion. `reverify` means the existing authority is called again. Reuse never
means attaching an old certificate object to a new PlanVersion.

## Lifecycle

```text
AssuranceBundle(old,new)
 -> semantic diff
 -> ACTAH/dependency forward closure
 -> fail-closed scope
 -> 22-condition reuse policy
 -> semantic cache validation
 -> ESCP -> Safety -> HITL -> Final Gate
 -> independent Full Verification Oracle
 -> equivalence comparison
 -> new derived certificates and links
 -> one assurance-store transaction
```

The engine is deterministic and contains no LLM call, action generator or
real-world executor. Existing authority adapters are typed callbacks to the
Prompt 1-8 authorities; no second Safety or Final Gate implementation exists.

## Fail closed and fallback

Incomplete diff/graph/closure/completeness, unknown critical changes, global
policy/resource/verifier/catalog changes, incompatible snapshots, invalid
lineage, changed plan ordering or cache integrity force full re-verification.
Fallback is recorded and is never counted as selective success. `UNKNOWN`,
`CONFLICTED`, revoked, incomplete or expired evidence cannot be reused.

## Boundary

The package is offline research infrastructure. It does not modify PlanVersion,
restore certificates, bypass ESCP/Safety/HITL/Final Gate, or enable execution.
Prompt 10 begins only after hidden-domain and external validity evaluation; this
Prompt 9 package does not claim that boundary.
