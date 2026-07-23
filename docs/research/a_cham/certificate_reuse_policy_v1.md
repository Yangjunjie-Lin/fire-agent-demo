# Certificate Reuse Policy v1

## Strict conditions

`StrictCertificateReusePolicy` evaluates exactly these 22 conditions:

1. canonical action identity; 2. action parameters; 3. PlanStep ordering;
4. predecessor semantics; 5. successor assumptions; 6. direct dependencies;
7. transitive safety dependencies; 8. dependency status is valid;
9. dependency source version; 10. snapshot compatibility; 11. temporal validity;
12. HITL scope validity; 13. policy bundle version; 14. resource bundle hash;
15. verifier name/version; 16. action catalog version; 17. no Prompt 6
invalidation; 18. no unresolved conflict; 19. dependency completeness;
20. source is not revoked; 21. complete deterministic source result; and
22. release context is unchanged.

Every decision records all checks, failed conditions, reason codes, source and
target hashes, PlanVersion IDs and a decision hash. Failed conditions are never
silently treated as a hit.

## Preservation versus proof reuse

Same-PlanVersion preservation is allowed only for a currently valid certificate
whose immutable object remains in its original history. Cross-version reuse can
only reuse a proof/result fragment; `DerivedCertificateIssuer` emits a new
certificate ID, current dependency hash, target PlanVersion, current snapshot,
verifier status and Final Gate reference. Old IDs and revocation timestamps are
never mutated.

Revoked, incomplete, invalid, unresolved, expired, unknown or conflicted source
material is `REUSE_REJECTED`. A new PlanVersion never inherits HITL receipts by
default; explicit scope compatibility is required and the target HITL stage is
revalidated.

## Reason codes and safety

Examples include `ACTION_SEMANTIC_IDENTITY_CHANGED`,
`HITL_SCOPE_INCOMPATIBLE`, `SOURCE_CERTIFICATE_REVOKED`,
`DEPENDENCY_COMPLETENESS_UNSATISFIED`, `POLICY_VERSION_MISMATCH`,
`VERIFIER_VERSION_MISMATCH` and `SOURCE_RESULT_INCOMPLETE`. The policy is a
deterministic safety predicate, not a model or a verifier authority.
